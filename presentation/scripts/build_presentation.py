"""Build the editable PPTX, PDF, and offline browser deck from one layout.

Uses actual interface captures; does not call an LLM or access the project DB.
Run with the separate presentation requirements, not the backend environment.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from html import escape
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdfcanvas

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'assets'
FONT_DIR = Path('/System/Library/Fonts/Supplemental')
FONTS = {'regular': FONT_DIR/'Arial.ttf', 'bold': FONT_DIR/'Arial Bold.ttf'}
W, H = 1600, 900
P = {'paper':'F6F4EE', 'navy':'12303D', 'teal':'007F7A', 'mint':'DEF0E9',
     'slate':'516670', 'line':'D6DED9', 'white':'FFFFFF', 'orange':'C55E38',
     'peach':'F8E7DB', 'pale':'EAF0F1'}

SCRIPT = [
"""I'm Priyanshi Jain, and this is ContextCompass.
In a long AI conversation, requirements change, but earlier recommendations can still depend on an outdated premise.
Imagine a trip budget of a thousand dollars, including the hotel. Later, your employer will pay for the hotel separately. Which earlier hotel and trip-length recommendations need updating?
The HCI problem is the user's work of finding those dependencies and deciding what to repair.
My research asks whether making this chain visible helps people recover accurately, with less effort.""",
"""ContextCompass connects four actions: track context, review a change, inspect its impact, and repair a selected answer.
The ledger records context with source turns and user or AI authorship. Separate structured LLM modules extract context, detect revisions, and trace which outputs relied on a changed premise.
Here is the working interface, using a deterministic travel scenario. The reimbursement message proposes a change. I can keep the old constraint or accept it. Acceptance reveals two affected answers. I repair only the hotel recommendation. The original remains in history, and the trip-length answer still awaits review.
This selective, user-controlled workflow is the key design. Claude uses the same interface. The dependency links are model judgments for users to inspect, rather than access to the model's internal reasoning.""",
"""The proposed contribution is an auditable path from a changed premise to affected advice and a user-chosen repair.
In a recorded run on twenty-eight development cases, the prototype detected fourteen labeled changes, with no false alerts among fourteen non-change cases. Extraction F1 was point eight. These are preliminary component checks, not held-out results.
Next, I'll compare conventional chat, a provenance ledger, and full ContextCompass using separate tasks and counterbalanced order.
I'll measure correctly identified stale advice, appropriate repairs that preserve valid content, completion time, and perceived effort. The participant study has not been conducted. Evaluating the combined workflow is the next milestone.""",
]
DURATIONS = [40, 70, 55]
TITLES = ['Research problem', 'Research approach', 'Contribution and evaluation']


def rgb(value):
    return tuple(int(value[i:i+2],16) for i in (0,2,4))


def font(size, bold=False):
    return ImageFont.truetype(str(FONTS['bold' if bold else 'regular']),size=size)


def wrapped(text, width, size, bold=False):
    f=font(size,bold)
    lines=[]
    for paragraph in text.split('\n'):
        current=''
        for word in paragraph.split():
            candidate=f'{current} {word}'.strip()
            if current and f.getlength(candidate)>width:
                lines.append(current)
                current=word
            else:
                current=candidate
        lines.append(current)
    return lines


class Slide:
    """Shared native shape/text layout, with SVG for the browser version."""
    def __init__(self, presentation, pdf, index):
        self.slide=presentation.slides.add_slide(presentation.slide_layouts[6])
        self.pdf=pdf
        self.svg=[]
        self.index=index
        self.rect(0,0,W,H,P['paper'])

    def rect(self,x,y,w,h,fill,stroke=None,radius=0):
        shape=self.slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                         Inches(x/120),Inches(y/120),Inches(w/120),Inches(h/120))
        shape.fill.solid(); shape.fill.fore_color.rgb=RGBColor.from_string(fill)
        if stroke:
            shape.line.color.rgb=RGBColor.from_string(stroke);shape.line.width=Pt(.8)
        else:shape.line.fill.background()
        if radius:
            shape.adjustments[0]=min(.5,radius/min(w,h))
        self.pdf.setFillColorRGB(*(v/255 for v in rgb(fill)))
        self.pdf.setStrokeColorRGB(*(v/255 for v in rgb(stroke or fill)))
        self.pdf.roundRect(x,H-y-h,w,h,radius,fill=1,stroke=bool(stroke))
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="#{fill}" stroke="#{stroke or fill}"/>')
        return shape

    def text(self,text,x,y,w,size=28,color=None,bold=False,line_height=None):
        color=color or P['navy'];line_height=line_height or size*1.22
        lines=wrapped(text,w,size,bold)
        box=self.slide.shapes.add_textbox(Inches(x/120),Inches(y/120),Inches(w/120),Inches((len(lines)*line_height+3)/120))
        tf=box.text_frame;tf.clear()
        tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
        tf.word_wrap=False
        for i,line in enumerate(lines):
            p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
            p.space_before=Pt(0);p.space_after=Pt(0);p.line_spacing=Pt(line_height*.6)
            run=p.add_run();run.text=line
            run.font.name='Arial';run.font.size=Pt(size*.6);run.font.bold=bold
            run.font.color.rgb=RGBColor.from_string(color)
            self.pdf.setFont('ArialBold' if bold else 'Arial',size)
            self.pdf.setFillColorRGB(*(v/255 for v in rgb(color)))
            self.pdf.drawString(x,H-y-size*.89-i*line_height,line)
            self.svg.append(f'<text x="{x}" y="{y+size*.89+i*line_height}" font-family="Arial, sans-serif" font-size="{size}" font-weight="{700 if bold else 400}" fill="#{color}">{escape(line)}</text>')
        return box

    def line(self,x1,y1,x2,y2,color=None,width=2):
        color=color or P['line']
        # Narrow rectangles avoid connector-end rendering differences.
        if x1==x2:self.rect(x1,y1,width,y2-y1,color)
        elif y1==y2:self.rect(x1,y1,x2-x1,width,color)
        else:raise ValueError('Axis-aligned lines only')

    def image(self,filename,x,y,w,h):
        path=ASSETS/filename
        self.slide.shapes.add_picture(str(path),Inches(x/120),Inches(y/120),Inches(w/120),Inches(h/120))
        self.pdf.drawImage(str(path),x,H-y-h,w,h,mask='auto')
        self.svg.append(f'<image href="assets/{escape(filename)}" x="{x}" y="{y}" width="{w}" height="{h}"/>')

    def footer(self,label):
        self.line(80,860,1520,860)
        self.text('ContextCompass  /  Priyanshi Jain',80,875,650,16,P['slate'])
        self.text(label,850,875,540,16,P['slate'])
        self.text(f'0{self.index+1} / 03',1435,875,100,16,P['teal'],True)

    def finalize(self):
        self.slide.notes_slide.notes_text_frame.text=SCRIPT[self.index]
        transition=OxmlElement('p:transition')
        transition.set('advClick','1');transition.set('advTm',str(DURATIONS[self.index]*1000))
        self.slide._element.insert_element_before(transition,'p:timing','p:extLst')
        self.pdf.showPage()
        if self.index<2:self.pdf.scale(.6,.6)
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900" aria-label="'+escape(TITLES[self.index])+'">'+''.join(self.svg)+'</svg>'


def prepare_media():
    # The second screenshot detail intentionally crops just the first impact
    # card, for legibility. The original full captures remain in assets/.
    image=Image.open(ASSETS/'03-impact-detail.png')
    image.crop((0,0,image.width,262)).save(ASSETS/'03-impact-first-card.png')
    image=Image.open(ASSETS/'04-selective-repair.png')
    image.crop((20,700,760,800)).save(ASSETS/'04-repair-answer-detail.png')
    capture=Path(os.environ.get('CAPTURE_DIR','/tmp/contextcompass-presentation-capture'))/'capture.json'
    final=ASSETS/'contextcompass-demo.mp4'
    if not capture.exists():
        if final.exists():
            # Rebuild from committed capture media in a fresh checkout.
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-y','-hide_banner','-loglevel','error',
                            '-ss','0.3','-i',str(final),'-frames:v','1',str(ASSETS/'video-poster.png')],check=True)
            return
        raise SystemExit('Capture the interface before building the presentation.')
    info=json.loads(capture.read_text())
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
    probe=subprocess.run([ffmpeg,'-hide_banner','-i',info['rawVideo']],capture_output=True,text=True).stderr
    match=re.search(r'Duration: (\d+):(\d+):([\d.]+)',probe)
    duration=int(match[1])*3600+int(match[2])*60+float(match[3])
    trim=max(0,duration-info['contentDuration']-.15)
    # Captions are added above the actual recording; the app itself is unchanged.
    heading=ASSETS/'video-caption.png'
    from PIL import ImageDraw
    banner=Image.new('RGB',(1440,74),'#12303D')
    draw=ImageDraw.Draw(banner)
    draw.text((28,19),'ContextCompass  |  Working interface demo',font=font(27,True),fill='white')
    draw.text((917,25),'Deterministic · synthetic data',font=font(20),fill='#B9DFD6')
    banner.save(heading)
    cmd=[ffmpeg,'-y','-hide_banner','-loglevel','error','-ss',str(trim),'-i',info['rawVideo'],
         '-loop','1','-i',str(heading),'-filter_complex',
         '[0:v]pad=1440:974:0:74:color=0x12303D[v];[v][1:v]overlay=0:0:shortest=1,tpad=stop_mode=clone:stop_duration=2[out]',
         '-map','[out]','-t','19','-c:v','libx264','-preset','medium',
         '-crf','21','-pix_fmt','yuv420p','-an','-movflags','+faststart',str(final)]
    subprocess.run(cmd,check=True)
    subprocess.run([ffmpeg,'-y','-hide_banner','-loglevel','error','-ss','0.3','-i',str(final),
                    '-frames:v','1',str(ASSETS/'video-poster.png')],check=True)
    summary={'mode':'deterministic','data':'synthetic travel demonstration',
             'duration_seconds':19,'captured_content_seconds':round(info['contentDuration'],2),'checks':info['checks'],
             'marks_seconds':info['marks'],'model_requests':0}
    (ROOT/'demo-verification.json').write_text(json.dumps(summary,indent=2)+'\n')


def build():
    prepare_media()
    for name,filename in [('Arial','regular'),('ArialBold','bold')]:
        pdfmetrics.registerFont(TTFont(name,str(FONTS[filename])))
    presentation=Presentation()
    presentation.slide_width=Inches(13+1/3);presentation.slide_height=Inches(7.5)
    presentation.core_properties.title='ContextCompass: Making assumption drift visible and repairable'
    presentation.core_properties.author='Priyanshi Jain'
    presentation.core_properties.subject='Three-minute HCI research presentation'
    pdf=pdfcanvas.Canvas(str(ROOT/'ContextCompass_3min.pdf'),pagesize=(960,540))
    pdf.setTitle(presentation.core_properties.title);pdf.setAuthor('Priyanshi Jain');pdf.scale(.6,.6)
    svgs=[]

    s=Slide(presentation,pdf,0)
    s.text('HCI RESEARCH  /  RESEARCH PROBLEM',80,48,1200,20,P['teal'],True)
    s.text('ContextCompass',80,103,1300,82,bold=True)
    s.text('Making assumption drift visible and repairable',84,205,1400,34,P['slate'])
    s.text('A premise changes.\nWhich earlier answers\nshould change with it?',80,325,740,49,bold=True,line_height=60)
    s.rect(80,574,680,142,P['white'],P['line'],16)
    s.text('ASSUMPTION DRIFT',104,596,610,18,P['orange'],True)
    s.text('Earlier advice still depends on a premise\nthe conversation has revised.',104,632,625,27,P['slate'])
    s.text('Research question',80,756,680,19,P['teal'],True)
    s.text('Can visible dependencies reduce repair effort\nwhile preserving correct advice?',80,788,760,26,bold=True)

    s.rect(850,317,670,112,P['navy'],radius=18)
    s.text('EARLIER PREMISE',876,338,600,18,'B9DFD6',True)
    s.text('$1,000 total budget, including hotel',876,376,615,30,P['white'],True)
    s.line(1184,431,1184,462,P['teal'],3)
    s.line(1002,462,1367,462,P['teal'],3)
    s.line(1002,462,1002,493,P['teal'],3)
    s.line(1367,462,1367,493,P['teal'],3)
    s.rect(850,493,307,115,P['white'],P['line'],16)
    s.text('Earlier answer',874,513,260,18,P['slate'])
    s.text('Hotel choice',874,549,260,31,bold=True)
    s.rect(1182,493,338,115,P['white'],P['line'],16)
    s.text('Earlier answer',1206,513,285,18,P['slate'])
    s.text('Trip length',1206,549,285,31,bold=True)
    s.rect(850,653,670,133,P['mint'],radius=18)
    s.text('NEW INFORMATION',876,675,600,18,P['teal'],True)
    s.text('Employer reimburses the hotel separately.',876,711,610,29,bold=True)
    s.text('The user must locate and reassess affected advice.',850,806,680,22,P['slate'])
    s.footer('Problem 40s  /  Total target 2:45')
    svgs.append(s.finalize())

    s=Slide(presentation,pdf,1)
    s.text('RESEARCH APPROACH  /  WORKING PROTOTYPE',80,48,1400,20,P['teal'],True)
    s.text('Trace the change. Let the user choose.',80,103,1450,55,bold=True)
    flow=[('01','Track with evidence'),('02','Review the change'),('03','Inspect the impact'),('04','Repair one answer')]
    for i,(n,label) in enumerate(flow):
        x=80+366*i
        s.rect(x,190,342,64,P['mint'] if i%2==0 else P['white'],P['line'],12)
        s.text(n,x+16,209,44,23,P['teal'],True)
        s.text(label,x+62,209,270,23,bold=True)
    s.rect(78,283,904,550,P['white'],P['line'],12)
    # Fit the entire 1440x974 video in a 900x545 region without distortion.
    video_width=806;video_height=545.2;video_x=127;video_y=285
    s.image('video-poster.png',video_x,video_y,video_width,video_height)
    movie=s.slide.shapes.add_movie(str(ASSETS/'contextcompass-demo.mp4'),Inches(video_x/120),
          Inches(video_y/120),Inches(video_width/120),Inches(video_height/120),
          poster_frame_image=str(ASSETS/'video-poster.png'),mime_type='video/mp4')
    # The embedded movie plays on click in PowerPoint. Browser deck has an
    # explicitly tested timed cue; Office playback cannot be verified here.
    s.rect(330,772,407,43,P['navy'],radius=12)
    link=s.text('PLAY 19s WORKING DEMO',351,783,375,21,P['white'],True)
    link.click_action.hyperlink.address='assets/contextcompass-demo.mp4'
    s.text('Review before changing context',1018,281,510,24,P['teal'],True)
    s.image('02-review-detail.png',1018,321,502,256.6)
    s.text('Inspect the affected earlier answer',1018,603,510,24,P['teal'],True)
    s.image('03-impact-first-card.png',1018,642,325,194.4)
    s.text('Source turns\n+ authorship\n\nOriginal answers\nare preserved',1362,655,160,20,P['slate'])
    s.footer('Approach 70s  /  Demo: deterministic, synthetic')
    svgs.append(s.finalize())

    s=Slide(presentation,pdf,2)
    s.text('CONTRIBUTION AND EVALUATION',80,48,1300,20,P['teal'],True)
    s.text('Make context repair inspectable.',80,103,1450,58,bold=True)
    s.rect(80,193,1440,87,P['navy'],radius=16)
    s.text('Proposed contribution',105,209,460,19,'B9DFD6',True)
    s.text('Evidence  →  changed premise  →  affected advice  →  user-selected repair',105,244,1380,29,P['white'],True)

    s.rect(80,321,624,476,P['white'],P['line'],18)
    s.text('IMPLEMENTED + PRELIMINARY CHECKS',106,347,570,19,P['teal'],True)
    s.text('28 development cases',106,394,565,38,bold=True)
    s.text('Recorded Claude component run',108,447,550,23,P['slate'])
    s.text('14/14',106,496,250,51,P['teal'],True)
    s.text('labeled changes detected',314,510,350,23,bold=True)
    s.text('0/14',106,572,250,51,P['teal'],True)
    s.text('non-change cases flagged',314,586,350,23,bold=True)
    s.text('0.80',106,648,250,51,P['orange'],True)
    s.text('extraction F1',314,662,350,23,bold=True)
    s.text('Prompt-tuning cases; draft lexical labels.\nNot held-out or participant results.',108,727,555,22,P['slate'])

    s.text('PLANNED HCI EVALUATION',764,342,750,19,P['teal'],True)
    for y,n,title,desc in [(390,'1','Conventional chat','Conversation only'),
                           (484,'2','Provenance ledger','Context + source turns'),
                           (578,'3','Full ContextCompass','Review + impact + selective repair')]:
        s.rect(764,y,54,54,P['mint'],radius=12)
        s.text(n,783,y+11,40,27,P['teal'],True)
        s.text(title,838,y-1,680,29,bold=True)
        s.text(desc,838,y+39,680,23,P['slate'])
    s.text('Outcomes',764,693,750,23,P['teal'],True)
    s.text('Stale-advice identification · appropriate repair\nPreservation of valid content · time · perceived effort',764,731,760,24,bold=True,line_height=33)
    s.text('Separate tasks; counterbalanced order. User study not yet conducted.',80,817,1440,23,P['slate'])
    s.footer('Evaluation 55s  /  Finish at 2:45')
    svgs.append(s.finalize())
    pdf.save()
    presentation.save(ROOT/'ContextCompass_3min.pptx')
    build_browser(svgs)
    notes=['# ContextCompass — 2:45 speaker script',
           '', 'Exactly three slides. Target sections: 40s + 70s + 55s = **165 seconds**, with a 15-second buffer below the three-minute limit.',
           '', 'The 19-second clip is narrated within slide 2. Do not pause narration to watch it. At a comfortable pace, aim to finish the words a few seconds before each slide advances.',
           '', 'Browser rehearsal: use **Start timed talk**. It advances at 0:40 and 1:50 and stops at 2:45. The demo starts 24 seconds into slide 2 (1:04 total).',
           '', 'PowerPoint: use Slide Show and click the embedded video as you reach “Here is the working interface.” PowerPoint may require “Use Timings” to honor the slide timings; rehearse on the presentation computer. The browser deck is the tested timed fallback.', '']
    total=0
    for i,text in enumerate(SCRIPT):
        count=len(text.split());total+=count
        notes.extend([f'## Slide {i+1} — {TITLES[i]} ({DURATIONS[i]} seconds; {count} words)', '', text, ''])
    notes.extend([f'Total narration: **{total} words**. At 125–135 words/minute this is approximately {round(total/135*60)}–{round(total/125*60)} seconds before short pauses. Rehearse once with the timer.',
                  '', '## If interrupted or running late', '',
                  'Move to slide 3 by 1:50. Keep the contribution, three conditions, and the fact that the user study is planned; omit the detailed component-score sentence if necessary. End by 2:45.',
                  '', '## Likely questions (outside the three-minute talk)', '',
                  '- **Is this a memory system?** The focus is maintaining inspectable provenance and repairing affected prior outputs after a revision, rather than only retrieving past context.',
                  '- **What is new?** The proposed contribution is the integrated evidence-to-impact-to-selective-repair interaction. Do not claim to be the first system to provide provenance, drift detection, or human control individually.',
                  '- **What runs now?** React/FastAPI prototype, Claude/OpenAI structured adapters, deterministic mode, three fixed conditions, session persistence/export/replay, and user-selected repair.',
                  '- **What do the scores mean?** One saved Claude run on 28 synthetic development fixtures used for prompt refinement. Drift uses labeled IDs; extraction uses draft lexical concept/category matching. Not held-out accuracy, and no measured human benefit yet.',
                  '- **Do dependency edges reveal reasoning?** No. They are evidence-grounded model judgments of reliance and may be wrong or incomplete.',
                  '- **Why a deterministic demo?** Reproducible interface behavior and no network dependency during the talk. The LLM path has separate recorded component checks. The clip is not presented as live Claude inference.',
                  '- **What will be compared?** The combined full workflow against conventional chat and a cumulative read-only provenance ledger. Baseline replies use the same ordinary prompt. The study does not isolate a single widget; model waiting time will be reported separately.',
                  '- **What remains before participants?** Adjudicated labels, reserved tasks, assignment and task-completion procedures, post-task questions, and a usability pilot. See ../docs/pilot_plan.md.',
                  '', '## Background references (not extra slides)', '',
                  '- Amershi et al. (CHI 2019), [Guidelines for Human-AI Interaction](https://www.microsoft.com/en-us/research/wp-content/uploads/2019/01/Guidelines-for-Human-AI-Interaction-camera-ready.pdf): relevant foundations include correction and user control.',
                  '- Wu, Terry & Cai (CHI 2022), [AI Chains: Transparent and Controllable Human-AI Interaction by Chaining Large Language Model Prompts](https://arxiv.org/abs/2110.01691): relevant prior work on inspectable, controllable LLM workflows. ContextCompass proposes an interaction centered on conversational revisions and prior-output repair.',
                  '', 'These references motivate the design; they do not establish a global novelty claim.', ''])
    (ROOT/'speaker_notes.md').write_text('\n'.join(notes))
    print(json.dumps({'slides':3,'target_seconds':sum(DURATIONS),'narration_words':total,
                      'outputs':['ContextCompass_3min.pptx','ContextCompass_3min.pdf','index.html','speaker_notes.md']}))


def build_browser(svgs):
    slides='\n'.join(f'<section class="slide" id="slide-{i+1}" aria-hidden="{str(i!=0).lower()}">{svg}</section>' for i,svg in enumerate(svgs))
    config=json.dumps({'durations':DURATIONS,'script':SCRIPT,'demoCue':64})
    html='''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ContextCompass — 2:45 research presentation</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#12303d;color:#fff;font-family:Arial,sans-serif;overflow:hidden}
#stage{position:absolute;inset:0 0 57px;display:flex;align-items:center;justify-content:center}
#canvas{position:relative;width:min(100vw,calc((100vh - 57px)*16/9));aspect-ratio:16/9;background:#f6f4ee}
.slide{display:none;position:absolute;inset:0}.slide.active{display:block}.slide svg{width:100%;height:100%;display:block}
#demo{position:absolute;left:7.9375%;top:31.6667%;width:50.375%;height:60.5778%;object-fit:contain;background:#12303d;display:none;z-index:3}
#demo.visible{display:block}#demo-button{position:absolute;left:20.625%;top:85.7778%;width:25.4375%;height:4.7778%;border:0;background:#12303d;color:white;font-weight:700;font-size:clamp(10px,1.2vw,21px);border-radius:10px;z-index:4;display:none}
#demo-button.visible{display:block}button{font:inherit;border:1px solid #69828b;border-radius:6px;background:transparent;color:white;padding:8px 11px;cursor:pointer}button:hover{background:#31505b}button:disabled{opacity:.4;cursor:default}
#toolbar{position:absolute;bottom:0;width:100%;height:57px;display:flex;gap:10px;align-items:center;padding:8px 20px;background:#12303d;font-size:14px}
#timer{font-variant-numeric:tabular-nums;margin-left:auto;white-space:nowrap;font-weight:bold}#status{color:#b9dfd6}#progress{position:absolute;bottom:57px;left:0;height:3px;background:#66d3bc;transition:width .1s linear;width:0}
#notes{position:absolute;top:0;right:0;max-width:540px;max-height:80vh;overflow:auto;background:#fff;color:#12303d;padding:28px;line-height:1.55;z-index:6;box-shadow:0 8px 50px #0005;display:none}#notes.open{display:block}#notes h2{margin-top:0}
@media print{body{background:white;overflow:visible}#stage,#canvas{display:block;position:static;width:100%;height:auto}.slide,.slide.active{display:block;position:relative;break-after:page;width:100vw;height:56.25vw}#toolbar,#progress,#notes,#demo,#demo-button{display:none!important}@page{size:landscape;margin:0}}
</style></head><body>
<main id="stage"><div id="canvas">''' +slides+'''
<video id="demo" muted playsinline preload="auto" poster="assets/video-poster.png" aria-label="Recorded deterministic ContextCompass interface demonstration"><source src="assets/contextcompass-demo.mp4" type="video/mp4"></video>
<button id="demo-button" type="button">Play 19s working demo</button></div></main>
<div id="progress"></div><nav id="toolbar" aria-label="Presentation controls">
<button id="start">Start timed talk</button><button id="pause" disabled>Pause</button><button id="restart">Reset</button>
<button id="prev" aria-label="Previous slide">←</button><button id="next" aria-label="Next slide">→</button>
<button id="fullscreen">Fullscreen</button><button id="toggle-notes">Notes</button>
<span id="status" role="status">Ready · 3 slides · 2:45 target</span><span id="timer" aria-live="off">0:00 / 2:45</span></nav>
<aside id="notes" aria-label="Speaker notes"></aside>
<script>const config='''+config+''';
const slides=[...document.querySelectorAll('.slide')],video=document.querySelector('#demo'),demoButton=document.querySelector('#demo-button');
const $=id=>document.getElementById(id),total=config.durations.reduce((a,b)=>a+b,0);
let index=0,elapsed=0,startedAt=0,running=false,finished=false,demoStarted=false;
function format(t){t=Math.floor(t);return `${Math.floor(t/60)}:${String(t%60).padStart(2,'0')}`}
function currentElapsed(){return Math.min(total,elapsed+(running?(performance.now()-startedAt)/1000:0))}
function playDemo(){demoStarted=true;video.currentTime=0;demoButton.classList.remove('visible');video.play().catch(()=>{demoButton.classList.add('visible');$('status').textContent='Click Play demo to allow video playback';})}
function show(n){index=Math.max(0,Math.min(2,n));slides.forEach((s,i)=>{s.classList.toggle('active',i===index);s.setAttribute('aria-hidden',String(i!==index))});
video.classList.toggle('visible',index===1);demoButton.classList.toggle('visible',index===1&&!demoStarted);if(index!==1)video.pause();
$('prev').disabled=index===0;$('next').disabled=index===2;$('notes').innerHTML=`<h2>Slide ${index+1}: ${['Problem','Approach','Contribution and evaluation'][index]}</h2><p>${config.script[index].split(String.fromCharCode(10)).join('</p><p>')}</p>`;
}
function reset(){running=false;finished=false;elapsed=0;demoStarted=false;video.pause();video.currentTime=0;$('start').disabled=false;$('pause').disabled=true;$('pause').textContent='Pause';$('status').textContent='Ready · 3 slides · 2:45 target';show(0);render()}
function start(){if(finished)reset();if(running)return;running=true;startedAt=performance.now();$('start').disabled=true;$('pause').disabled=false;$('pause').textContent='Pause';$('status').textContent='Timed talk running · stop by 2:45';}
function pause(){if(running){elapsed=currentElapsed();running=false;video.pause();$('start').disabled=false;$('pause').disabled=true;$('status').textContent='Paused';}}
function render(){const t=currentElapsed();$('timer').textContent=`${format(t)} / 2:45`;$('progress').style.width=`${t/total*100}%`;
if(running){const expected=t<40?0:t<110?1:2;if(expected!==index)show(expected);
if(t>=config.demoCue&&index===1&&!demoStarted)playDemo();
if(index===1&&demoStarted&&video.paused&&!video.ended&&t>=config.demoCue&&t<config.demoCue+video.duration)video.play().catch(()=>{});
if(t>=total){elapsed=total;running=false;finished=true;video.pause();$('pause').disabled=true;$('start').disabled=false;$('status').textContent='Finished at 2:45 · 15-second buffer';}}
}
function manual(n){pause();show(n)}
$('start').onclick=start;$('pause').onclick=pause;$('restart').onclick=reset;$('next').onclick=()=>manual(index+1);$('prev').onclick=()=>manual(index-1);
demoButton.onclick=playDemo;$('toggle-notes').onclick=()=>$('notes').classList.toggle('open');$('fullscreen').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
document.addEventListener('keydown',event=>{if(event.target.tagName==='BUTTON'&&event.key===' ')return;
if(event.key==='ArrowRight')manual(index+1);if(event.key==='ArrowLeft')manual(index-1);if(event.key===' '){event.preventDefault();running?pause():start()}if(event.key.toLowerCase()==='r')reset();if(event.key.toLowerCase()==='n')$('notes').classList.toggle('open')});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&running)pause()});
show(0);setInterval(render,100);window.presentation={getState:()=>({index,elapsed:currentElapsed(),running,finished,demoStarted,total}),show:manual};
</script></body></html>'''
    (ROOT/'index.html').write_text(html)


if __name__=='__main__':build()
