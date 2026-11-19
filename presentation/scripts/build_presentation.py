"""Build the editable PPTX, PDF, and offline browser deck from one layout.

Uses actual interface captures; does not call an LLM or access the project DB.
Run with the separate presentation requirements, not the backend environment.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from copy import deepcopy
from html import escape
from pathlib import Path

import imageio_ffmpeg
from PIL import ImageFont
from lxml import etree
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
FONT_DIR = ASSETS/'fonts'
FONTS = {'regular': FONT_DIR/'Roboto-Regular.ttf', 'bold': FONT_DIR/'Roboto-Bold.ttf',
         'heading': FONT_DIR/'ArchivoBlack-Regular.ttf'}
W, H = 1600, 900
P = {'paper':'FFFFFF', 'navy':'111111', 'teal':'1649FF', 'mint':'F1F3F8',
     'slate':'555555', 'line':'D9D9D9', 'white':'FFFFFF', 'orange':'111111'}
TEMPLATE_URL = 'https://www.slidescarnival.com/template/minimalist-thesis-defense/21360'
DESIGN_CREDIT = ('Design credit (not spoken): Adapted from Simple Minimalist Thesis Defense '
                 f'by SlidesCarnival, {TEMPLATE_URL}, under CC BY 4.0 '
                 '(https://creativecommons.org/licenses/by/4.0/). Content and layout adapted for ContextCompass.')
VIDEO = {'x':80, 'y':228, 'width':970, 'height':606.25}

SCRIPT = [
"""Hi everyone, I'm Priyanshi, and this is ContextCompass.
Imagine planning a trip with an AI assistant. Your thousand-dollar budget includes the hotel, so that shapes its hotel and trip-length recommendations.
Later, your employer agrees to pay for the hotel separately.
Now some of the earlier advice may need to change, and you have to figure out which parts.
That's the problem I'm calling assumption drift. I'm looking at how people can find and update affected advice without rereading the whole conversation.""",
"""Here's how ContextCompass handles that example.
The panel on the right tracks the important details and where they came from. Three LLM modules extract context, detect changes, and trace which answers used it.
In the demo, the reimbursement message brings up this review. I can keep the old budget or accept the update.
When I accept, I see two earlier answers that depended on that budget. I choose to update only the hotel recommendation.
The revised answer is added to the chat. The original is preserved, and the trip-length answer is still available for review.
This recording uses deterministic mode so the interaction is repeatable. Claude uses the same interface.
So I can update the answer I need while keeping the rest of the conversation in place.""",
"""My contribution is connecting a changed detail to the advice it affected, with the user choosing what to update.
In twenty-eight synthetic development examples, the AI components found all fourteen labeled changes, with no false alerts on the fourteen non-change examples. Extraction F1 was point eight.
Next, I'll compare regular chat, chat with a list of important details, and full ContextCompass. Each person will try all three on different tasks, with the order changed from person to person. I'll measure whether people fix the right answers, preserve useful advice, and use less time and effort.
The question is whether making these connections visible actually makes a long AI conversation easier to manage.""",
]
DURATIONS = [40, 70, 55]
TITLES = ['Research problem', 'Research approach', 'Contribution and evaluation']


def rgb(value):
    return tuple(int(value[i:i+2],16) for i in (0,2,4))


def font(size, bold=False, heading=False):
    return ImageFont.truetype(str(FONTS['heading' if heading else 'bold' if bold else 'regular']),size=size)


def wrapped(text, width, size, bold=False, heading=False):
    f=font(size,bold,heading)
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
        self.template_corner(1370,58,150,87.5)

    def template_corner(self,x,y,w,h):
        """Reuse the native triangle group from the selected template.

        The same source polygons are drawn into PDF/SVG; the PPTX retains
        the editable DrawingML group rather than a screenshot of a theme.
        """
        ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main',
            'p':'http://schemas.openxmlformats.org/presentationml/2006/main'}
        group=etree.parse(str(ROOT/'template/sc00332-corner.xml')).getroot()
        native=deepcopy(group)
        transform=native.find('p:grpSpPr/a:xfrm',ns)
        transform.find('a:off',ns).set('x',str(Inches(x/120)))
        transform.find('a:off',ns).set('y',str(Inches(y/120)))
        transform.find('a:ext',ns).set('cx',str(Inches(w/120)))
        transform.find('a:ext',ns).set('cy',str(Inches(h/120)))
        native.find('p:nvGrpSpPr/p:cNvPr',ns).set('name','SlidesCarnival SC00332 template motif')
        self.slide.shapes._spTree.insert_element_before(native,'p:extLst')
        extent=group.find('p:grpSpPr/a:xfrm/a:chExt',ns)
        ex,ey=int(extent.get('cx')),int(extent.get('cy'))
        for child in group.findall('p:grpSp',ns):
            t=child.find('p:grpSpPr/a:xfrm',ns)
            off=t.find('a:off',ns);size=t.find('a:ext',ns)
            ox,oy=int(off.get('x')),int(off.get('y'))
            cw,ch=int(size.get('cx')),int(size.get('cy'))
            path=child.find('p:sp/p:spPr/a:custGeom/a:pathLst/a:path',ns)
            color=child.find('p:sp/p:spPr/a:solidFill/a:srgbClr',ns).get('val')
            pw,ph=int(path.get('w')),int(path.get('h'))
            points=[(x+w*(ox+int(pt.get('x'))/pw*cw)/ex,
                     y+h*(oy+int(pt.get('y'))/ph*ch)/ey) for pt in path.findall('.//a:pt',ns)]
            p=self.pdf.beginPath();p.moveTo(points[0][0],H-points[0][1])
            for px,py in points[1:]:p.lineTo(px,H-py)
            p.close();self.pdf.setFillColorRGB(*(v/255 for v in rgb(color)))
            self.pdf.drawPath(p,fill=1,stroke=0)
            self.svg.append('<polygon points="'+' '.join(f'{px},{py}' for px,py in points)+f'" fill="#{color}"/>')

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

    def text(self,text,x,y,w,size=28,color=None,bold=False,line_height=None,heading=False):
        color=color or P['navy'];line_height=line_height or size*1.22
        lines=wrapped(text,w,size,bold,heading)
        box=self.slide.shapes.add_textbox(Inches(x/120),Inches(y/120),Inches(w/120),Inches((len(lines)*line_height+3)/120))
        tf=box.text_frame;tf.clear()
        tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=0
        tf.word_wrap=False
        for i,line in enumerate(lines):
            p=tf.paragraphs[0] if i==0 else tf.add_paragraph()
            p.space_before=Pt(0);p.space_after=Pt(0);p.line_spacing=Pt(line_height*.6)
            run=p.add_run();run.text=line
            run.font.name='Archivo Black' if heading else 'Roboto';run.font.size=Pt(size*.6);run.font.bold=bold and not heading
            run.font.color.rgb=RGBColor.from_string(color)
            self.pdf.setFont('ArchivoBlack' if heading else 'RobotoBold' if bold else 'Roboto',size)
            self.pdf.setFillColorRGB(*(v/255 for v in rgb(color)))
            self.pdf.drawString(x,H-y-size*.89-i*line_height,line)
            family='Archivo Black' if heading else 'Roboto'
            self.svg.append(f'<text x="{x}" y="{y+size*.89+i*line_height}" font-family="{family}, sans-serif" font-size="{size}" font-weight="{700 if bold and not heading else 400}" fill="#{color}">{escape(line)}</text>')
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

    def header_rule(self):
        self.line(80,177,1520,177,P['navy'],2)
        self.rect(76,173,10,10,P['navy'])
        self.rect(1516,173,10,10,P['navy'])

    def finalize(self):
        notes=SCRIPT[self.index]+('\n\n'+DESIGN_CREDIT if self.index==2 else '')
        self.slide.notes_slide.notes_text_frame.text=notes
        transition=OxmlElement('p:transition')
        transition.set('advClick','1');transition.set('advTm',str(DURATIONS[self.index]*1000))
        self.slide._element.insert_element_before(transition,'p:timing','p:extLst')
        self.pdf.showPage()
        if self.index<2:self.pdf.scale(.6,.6)
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900" aria-label="'+escape(TITLES[self.index])+'">'+''.join(self.svg)+'</svg>'


def prepare_media():
    # Reuse the verified synthetic capture. No backend or provider is called.
    final=ASSETS/'contextcompass-demo.mp4'
    capture=Path(os.environ.get('CAPTURE_DIR','/tmp/contextcompass-presentation-capture'))/'capture.json'
    fresh_capture=capture.exists() and (not final.exists() or capture.stat().st_mtime>final.stat().st_mtime)
    if not final.exists() or fresh_capture:
        if not capture.exists():raise SystemExit('The committed synthetic demo media or a fresh capture is required.')
        info=json.loads(capture.read_text())
        ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
        probe=subprocess.run([ffmpeg,'-hide_banner','-i',info['rawVideo']],capture_output=True,text=True).stderr
        match=re.search(r'Duration: (\d+):(\d+):([\d.]+)',probe)
        duration=int(match[1])*3600+int(match[2])*60+float(match[3])
        trim=max(0,duration-info['contentDuration']-.15)
        subprocess.run([ffmpeg,'-y','-hide_banner','-loglevel','error','-ss',str(trim),'-i',info['rawVideo'],
                        '-vf','tpad=stop_mode=clone:stop_duration=2','-t','19','-c:v','libx264',
                        '-preset','medium','-crf','21','-pix_fmt','yuv420p','-an','-movflags','+faststart',str(final)],check=True)
        summary={'mode':'deterministic','data':'synthetic travel demonstration','duration_seconds':19,
                 'checks':info['checks'],'marks_seconds':info['marks'],'model_requests':0}
        (ROOT/'demo-verification.json').write_text(json.dumps(summary,indent=2)+'\n')
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
    probe=subprocess.run([ffmpeg,'-hide_banner','-i',str(final)],capture_output=True,text=True).stderr
    dimensions=re.search(r'Video:.*?(\d{3,5})x(\d{3,5})',probe)
    if not dimensions:raise ValueError('Cannot read demo video dimensions')
    if int(dimensions[2])==974:
        # Remove the former decorative header, preserving every app frame.
        with tempfile.TemporaryDirectory(prefix='contextcompass-media-') as temporary:
            clean=Path(temporary)/'demo.mp4'
            subprocess.run([ffmpeg,'-y','-hide_banner','-loglevel','error','-i',str(final),
                            '-vf','crop=iw:ih-74:0:74','-c:v','libx264','-preset','medium',
                            '-crf','18','-pix_fmt','yuv420p','-an','-movflags','+faststart',str(clean)],check=True)
            final.write_bytes(clean.read_bytes())
    elif int(dimensions[2])!=900:
        raise ValueError('Unexpected demo video format; expected the actual 1440x900 interface')
    # The static fallback shows the completed repair; playback starts normally.
    subprocess.run([ffmpeg,'-y','-hide_banner','-loglevel','error','-ss','17','-i',str(final),
                    '-frames:v','1',str(ASSETS/'video-poster.png')],check=True)


def build():
    prepare_media()
    for name,filename in [('Roboto','regular'),('RobotoBold','bold'),('ArchivoBlack','heading')]:
        pdfmetrics.registerFont(TTFont(name,str(FONTS[filename])))
    presentation=Presentation()
    presentation.slide_width=Inches(13+1/3);presentation.slide_height=Inches(7.5)
    presentation.core_properties.title='ContextCompass: Making assumption drift visible and repairable'
    presentation.core_properties.author='Priyanshi Jain'
    presentation.core_properties.subject='Three-minute HCI research presentation'
    presentation.core_properties.comments=f'Adapted from Simple Minimalist Thesis Defense by SlidesCarnival; {TEMPLATE_URL}; CC BY 4.0.'
    pdf=pdfcanvas.Canvas(str(ROOT/'ContextCompass_3min.pdf'),pagesize=(960,540))
    pdf.setTitle(presentation.core_properties.title);pdf.setAuthor('Priyanshi Jain');pdf.scale(.6,.6)
    pdf.setSubject(DESIGN_CREDIT)
    svgs=[]

    s=Slide(presentation,pdf,0)
    s.text('1 / Research problem',80,30,1200,19,P['teal'])
    s.text('ContextCompass',80,68,1220,64,heading=True)
    s.text('Updating AI advice when the plan changes',82,139,1220,27,P['slate'])
    s.header_rule()
    s.text('A new detail can change old advice.',80,258,610,43,bold=True,line_height=52)
    s.text('In a long chat, a change of plans can make earlier recommendations out of date.',80,402,610,30,line_height=41)
    s.text('People have to work out which earlier answers were affected. This is assumption drift.',80,570,610,30,line_height=41)

    s.text('Example: planning a trip',850,255,650,27,bold=True)
    s.text('Initial requirement',850,313,630,21,P['slate'])
    s.text('“$1,000 for the trip,\nincluding the hotel.”',850,354,630,35,line_height=45)
    s.text('New information',850,479,630,21,P['slate'])
    s.text('“My employer will reimburse\nthe hotel separately.”',850,520,650,35,line_height=45)
    s.line(850,640,1518,640,P['line'],1)
    s.text('Which hotel and trip-length\nrecommendations need review?',850,665,670,29,bold=True,line_height=38)
    s.text('Research question',80,755,1400,21,P['teal'],True)
    s.text('Can people find and fix affected advice with less effort?',80,795,1430,30,bold=True)
    svgs.append(s.finalize())

    s=Slide(presentation,pdf,1)
    s.text('2 / Research approach',80,30,1200,19,P['teal'])
    s.text('How ContextCompass works',80,80,1220,53,heading=True)
    s.header_rule()
    # Frame the recording as a separate window, including its player controls.
    s.rect(74,196,994,695,'E6E8EC',radius=12)
    s.rect(68,190,994,695,P['white'],'ADB5BF',radius=12)
    s.rect(69,191,992,31,'F1F3F5',radius=11)
    s.rect(69,207,992,15,'F1F3F5')
    for x in (86,101,116):s.rect(x,202,8,8,'AEB6C0',radius=4)
    s.text('ContextCompass demo',140,195,720,20,P['slate'])
    s.line(69,222,1061,222,'D2D7DD',1)
    video_x,video_y,video_width,video_height=(VIDEO[k] for k in ['x','y','width','height'])
    s.image('video-poster.png',video_x,video_y,video_width,video_height)
    movie=s.slide.shapes.add_movie(str(ASSETS/'contextcompass-demo.mp4'),Inches(video_x/120),
          Inches(video_y/120),Inches(video_width/120),Inches(video_height/120),
          poster_frame_image=str(ASSETS/'video-poster.png'),mime_type='video/mp4')
    # The embedded movie plays on click in PowerPoint. Browser deck has an
    # explicitly tested timed cue; Office playback cannot be verified here.
    link=s.text('Play demo (19 seconds)',80,847,320,22,P['teal'],True)
    link.click_action.hyperlink.address='assets/contextcompass-demo.mp4'
    s.text('Deterministic mode · synthetic example',405,849,640,21,P['slate'])
    for y,title,description in [
        (230,'1. Keep track of context','Keep the source message and author.'),
        (370,'2. Check what changed','Accept the change or keep the earlier detail.'),
        (510,'3. Find affected answers','See the earlier answers that used it.'),
        (650,'4. Update one answer','Add a revised answer. Keep the original.'),
    ]:
        s.text(title,1100,y,430,27,bold=True)
        s.text(description,1100,y+47,420,25,P['slate'],line_height=34)
    s.text('Three LLM modules: context extraction,\ndrift detection, and dependency tracing.',1100,790,430,21,P['slate'],line_height=28)
    svgs.append(s.finalize())

    s=Slide(presentation,pdf,2)
    s.text('3 / Contribution and evaluation',80,30,1200,19,P['teal'])
    s.text('Contribution and evaluation',80,80,1220,51,heading=True)
    s.header_rule()
    s.text('The contribution',80,222,1400,24,P['teal'],True)
    s.text('Show where a detail came from and which answers used it.\nThe user decides what to update.',80,266,1420,33,line_height=43)

    s.text('Early prototype checks',80,405,620,32,bold=True)
    s.text('28 synthetic development cases',80,465,650,28)
    s.text('Drift: 14/14 labeled changes detected',80,515,650,28)
    s.text('False alerts: 0/14 non-change cases',80,565,650,28)
    s.text('Extraction F1: 0.80',80,615,650,28)
    s.text('Recorded Claude run on development examples.\nThese numbers describe the AI components.',80,695,650,23,P['slate'],line_height=32)

    s.text('User evaluation',850,405,670,32,bold=True)
    s.text('Compare three interfaces',850,465,670,23,P['slate'],True)
    s.text('Regular chat\nChat with a list of key details\nFull ContextCompass',850,505,670,28,line_height=39)
    s.text("What I'll measure",850,650,670,23,P['slate'],True)
    s.text('Finding and fixing the right answers\nUseful advice preserved; time and effort',850,690,680,28,line_height=39)
    s.text('Different tasks; the order varies by person.\nThe same model in each version.',850,790,680,23,P['slate'],line_height=30)
    svgs.append(s.finalize())
    pdf.save()
    presentation.save(ROOT/'ContextCompass_3min.pptx')
    build_browser(svgs)
    notes=['# ContextCompass — 2:45 speaker script',
           '', 'Exactly three slides. Target sections: 40s + 70s + 55s = **165 seconds**, with a 15-second buffer below the three-minute limit.',
           '', 'The 19-second clip is narrated within slide 2. Do not pause narration to watch it. At a comfortable pace, aim to finish the words a few seconds before each slide advances.',
           '', 'Browser rehearsal: use **Start timed talk**. It advances at 0:40 and 1:50 and stops at 2:45. The demo starts 18 seconds into slide 2 (0:58 total), around “In the demo…”. Keep speaking over it.',
           '', 'PowerPoint: use Slide Show and click the embedded video as you reach “In the demo…”. PowerPoint may require “Use Timings” to honor the slide timings; rehearse on the presentation computer. The browser deck is the tested timed fallback.', '']
    total=0
    for i,text in enumerate(SCRIPT):
        count=len(text.split());total+=count
        notes.extend([f'## Slide {i+1} — {TITLES[i]} ({DURATIONS[i]} seconds; {count} words)', '', text, ''])
    notes.extend([f'Total narration: **{total} words**. At 125–135 words/minute this is approximately {round(total/135*60)}–{round(total/125*60)} seconds before short pauses. Rehearse once with the timer.',
                  '', '## If interrupted or running late', '',
                  'Move to slide 3 by 1:50. Keep the contribution and the three-interface comparison; shorten the score explanation if needed. End by 2:45.',
                  '', '## Likely questions (outside the three-minute talk)', '',
                  '- **How is this different from memory?** Remembering a detail is one part of it. ContextCompass also shows which earlier answers used that detail and lets me choose which answer to update.',
                  '- **What is your contribution?** I am bringing source information, affected answers, and selective repair into one workflow. The research question is whether that combination helps people manage a changing conversation.',
                  '- **What works now?** I can chat, inspect context, accept or keep a proposed change, and update one answer. Sessions are saved, and all three comparison conditions are available.',
                  '- **What do the scores mean?** They come from one recorded Claude run on 28 synthetic development examples used to refine the prompts. They check the AI modules. Extraction uses draft concept/category labels, so the numbers depend on those labels.',
                  '- **Are those user-study results?** The reported numbers are component checks. The user comparison is the next evaluation phase: whether people fix the right answers and use less time and effort.',
                  '- **Do the links show the model’s internal reasoning?** They are predictions about which details an answer used, supported by text from that answer. They can be wrong, so I show them for review.',
                  '- **Why use a deterministic recording?** It makes the interaction repeatable and works offline. Claude uses the same controls; its component results are shown separately.',
                  '- **What are you comparing?** Regular chat, chat with a visible list of key details, and full ContextCompass. The first two use the same reply prompt. The full version also uses the changes the user accepts and the repair controls.',
                  '- **Could model waiting time affect the comparison?** Yes. The conditions make different numbers of model calls, so I record inference durations as well as total task time.',
                  '', '## Background references (not extra slides)', '',
                  '- Amershi et al. (CHI 2019), [Guidelines for Human-AI Interaction](https://www.microsoft.com/en-us/research/wp-content/uploads/2019/01/Guidelines-for-Human-AI-Interaction-camera-ready.pdf): relevant foundations include correction and user control.',
                  '- Wu, Terry & Cai (CHI 2022), [AI Chains: Transparent and Controllable Human-AI Interaction by Chaining Large Language Model Prompts](https://arxiv.org/abs/2110.01691): relevant prior work on inspectable, controllable LLM workflows. ContextCompass proposes an interaction centered on conversational revisions and prior-output repair.',
                  '', 'These references motivate the design; they do not establish a global novelty claim.',
                  '', '## Design credit (not spoken)', '', DESIGN_CREDIT, ''])
    (ROOT/'speaker_notes.md').write_text('\n'.join(notes))
    print(json.dumps({'slides':3,'target_seconds':sum(DURATIONS),'narration_words':total,
                      'outputs':['ContextCompass_3min.pptx','ContextCompass_3min.pdf','index.html','speaker_notes.md']}))


def build_browser(svgs):
    slides='\n'.join(f'<section class="slide" id="slide-{i+1}" aria-hidden="{str(i!=0).lower()}">{svg}</section>' for i,svg in enumerate(svgs))
    config=json.dumps({'durations':DURATIONS,'script':SCRIPT,'demoCue':58,'video':VIDEO,'templateUrl':TEMPLATE_URL})
    html='''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ContextCompass — 2:45 research presentation</title>
<style>
@font-face{font-family:Roboto;src:url('assets/fonts/Roboto-Regular.ttf')}@font-face{font-family:Roboto;src:url('assets/fonts/Roboto-Bold.ttf');font-weight:700}@font-face{font-family:'Archivo Black';src:url('assets/fonts/ArchivoBlack-Regular.ttf')}
*{box-sizing:border-box}body{margin:0;background:#e7e7e7;color:#111;font-family:Roboto,Arial,sans-serif;overflow:hidden}
#stage{position:absolute;inset:0 0 57px;display:flex;align-items:center;justify-content:center}
#canvas{position:relative;width:min(100vw,calc((100vh - 57px)*16/9));aspect-ratio:16/9;background:white}
.slide{display:none;position:absolute;inset:0}.slide.active{display:block}.slide svg{width:100%;height:100%;display:block}
#demo{position:absolute;left:5%;top:25.333333%;width:60.625%;height:67.361111%;object-fit:contain;background:white;display:none;z-index:3}
#demo.visible{display:block}#demo-button{position:absolute;left:5%;top:94.111111%;width:20%;height:3.4%;border:0;background:white;color:#1649ff;font-weight:700;font-size:clamp(10px,1.375vw,22px);border-radius:0;z-index:4;display:none;text-align:left;padding:0;text-decoration:underline}
#demo-button.visible{display:block}#demo-pause{position:absolute;left:53.4375%;top:93.555556%;width:12.1875%;height:4.222222%;font-size:clamp(10px,1.25vw,20px);z-index:4;display:none;padding:0 6px}#demo-pause.visible{display:block}button{font:inherit;border:1px solid #bbb;border-radius:3px;background:white;color:#111;padding:8px 11px;cursor:pointer}button:hover{background:#f1f1f1}button:disabled{opacity:.4;cursor:default}
#toolbar{position:absolute;bottom:0;width:100%;height:57px;display:flex;gap:10px;align-items:center;padding:8px 20px;background:#f8f8f8;font-size:14px;border-top:1px solid #ccc}
#timer{font-variant-numeric:tabular-nums;margin-left:auto;white-space:nowrap;font-weight:bold}#status{color:#555}#progress{position:absolute;bottom:57px;left:0;height:3px;background:#1649ff;transition:width .1s linear;width:0}
#notes{position:absolute;top:0;right:0;max-width:540px;max-height:80vh;overflow:auto;background:#fff;color:#111;padding:28px;line-height:1.55;z-index:6;box-shadow:0 8px 50px #0005;display:none}#notes.open{display:block}#notes h2{margin-top:0}
@media print{body{background:white;overflow:visible}#stage,#canvas{display:block;position:static;width:100%;height:auto}.slide,.slide.active{display:block;position:relative;break-after:page;width:100vw;height:56.25vw}#toolbar,#progress,#notes,#demo,#demo-button,#demo-pause{display:none!important}@page{size:landscape;margin:0}}
</style></head><body>
<main id="stage"><div id="canvas">''' +slides+'''
<video id="demo" muted playsinline preload="auto" poster="assets/video-poster.png" aria-label="Recorded deterministic ContextCompass interface demonstration"><source src="assets/contextcompass-demo.mp4" type="video/mp4"></video>
<button id="demo-button" type="button" aria-controls="demo">Play demo (19 seconds)</button>
<button id="demo-pause" type="button" aria-controls="demo" disabled>Pause demo</button></div></main>
<div id="progress"></div><nav id="toolbar" aria-label="Presentation controls">
<button id="start">Start timed talk</button><button id="pause" disabled>Pause</button><button id="restart">Reset</button>
<button id="prev" aria-label="Previous slide">←</button><button id="next" aria-label="Next slide">→</button>
<button id="fullscreen">Fullscreen</button><button id="toggle-notes">Notes</button>
<span id="status" role="status">Ready · 3 slides · 2:45 target</span><span id="timer" aria-live="off">0:00 / 2:45</span></nav>
<aside id="notes" aria-label="Speaker notes"></aside>
<script>const config='''+config+''';
const slides=[...document.querySelectorAll('.slide')],video=document.querySelector('#demo'),demoButton=document.querySelector('#demo-button'),demoPause=document.querySelector('#demo-pause');
const $=id=>document.getElementById(id),total=config.durations.reduce((a,b)=>a+b,0);
let index=0,elapsed=0,startedAt=0,running=false,finished=false,demoStarted=false,demoPausedByUser=false;
function format(t){t=Math.floor(t);return `${Math.floor(t/60)}:${String(t%60).padStart(2,'0')}`}
function currentElapsed(){return Math.min(total,elapsed+(running?(performance.now()-startedAt)/1000:0))}
function updateDemoControls(){
demoButton.classList.toggle('visible',index===1);demoPause.classList.toggle('visible',index===1);
demoButton.textContent=demoStarted?'Replay demo (19 seconds)':'Play demo (19 seconds)';
demoPause.disabled=!demoStarted||video.ended;demoPause.textContent=demoStarted&&video.paused&&!video.ended?'Resume demo':'Pause demo';
}
function resumeDemo(){demoPausedByUser=false;video.play().catch(()=>{if(index===1)$('status').textContent='Click Play demo to allow video playback';}).finally(updateDemoControls)}
function playDemo(){demoStarted=true;demoPausedByUser=false;video.currentTime=0;resumeDemo();updateDemoControls()}
function toggleDemoPause(){if(video.paused){resumeDemo()}else{demoPausedByUser=true;video.pause()}updateDemoControls()}
function show(n){index=Math.max(0,Math.min(2,n));slides.forEach((s,i)=>{s.classList.toggle('active',i===index);s.setAttribute('aria-hidden',String(i!==index))});
video.classList.toggle('visible',index===1);if(index!==1)video.pause();updateDemoControls();
$('prev').disabled=index===0;$('next').disabled=index===2;$('notes').innerHTML=`<h2>Slide ${index+1}: ${['Problem','Approach','Contribution and evaluation'][index]}</h2><p>${config.script[index].split(String.fromCharCode(10)).join('</p><p>')}</p>`+(index===2?`<hr><p><small>Design credit (not spoken): Adapted from <a href="${config.templateUrl}" target="_blank" rel="noreferrer">Simple Minimalist Thesis Defense by SlidesCarnival</a>, under CC BY 4.0. Content and layout adapted for ContextCompass.</small></p>`:'');
}
function reset(){running=false;finished=false;elapsed=0;demoStarted=false;demoPausedByUser=false;video.pause();video.currentTime=0;$('start').disabled=false;$('pause').disabled=true;$('pause').textContent='Pause';$('status').textContent='Ready · 3 slides · 2:45 target';show(0);render()}
function start(){if(finished)reset();if(running)return;running=true;startedAt=performance.now();$('start').disabled=true;$('pause').disabled=false;$('pause').textContent='Pause';$('status').textContent='Timed talk running · stop by 2:45';if(index===1&&demoStarted&&!demoPausedByUser&&!video.ended)resumeDemo();}
function pause(){if(running){elapsed=currentElapsed();running=false;video.pause();$('start').disabled=false;$('pause').disabled=true;$('status').textContent='Paused';}}
function render(){const t=currentElapsed();$('timer').textContent=`${format(t)} / 2:45`;$('progress').style.width=`${t/total*100}%`;
if(running){const expected=t<40?0:t<110?1:2;if(expected!==index)show(expected);
if(t>=config.demoCue&&index===1&&!demoStarted)playDemo();
if(t>=total){elapsed=total;running=false;finished=true;video.pause();$('pause').disabled=true;$('start').disabled=false;$('status').textContent='Finished at 2:45 · 15-second buffer';}}
}
function manual(n){pause();show(n)}
$('start').onclick=start;$('pause').onclick=pause;$('restart').onclick=reset;$('next').onclick=()=>manual(index+1);$('prev').onclick=()=>manual(index-1);
demoButton.onclick=playDemo;demoPause.onclick=toggleDemoPause;for(const event of ['play','pause','ended','loadedmetadata'])video.addEventListener(event,updateDemoControls);$('toggle-notes').onclick=()=>$('notes').classList.toggle('open');$('fullscreen').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
document.addEventListener('keydown',event=>{if(event.target.tagName==='BUTTON'&&event.key===' ')return;
if(event.key==='ArrowRight')manual(index+1);if(event.key==='ArrowLeft')manual(index-1);if(event.key===' '){event.preventDefault();running?pause():start()}if(event.key.toLowerCase()==='r')reset();if(event.key.toLowerCase()==='n')$('notes').classList.toggle('open')});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&running)pause()});
const media=document.querySelector('#demo');media.style.left=`${config.video.x/16}%`;media.style.top=`${config.video.y/9}%`;media.style.width=`${config.video.width/16}%`;media.style.height=`${config.video.height/9}%`;
show(0);setInterval(render,100);window.presentation={getState:()=>({index,elapsed:currentElapsed(),running,finished,demoStarted,total}),show:manual};
</script></body></html>'''
    (ROOT/'index.html').write_text(html)


if __name__=='__main__':build()
