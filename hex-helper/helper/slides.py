# SPDX-License-Identifier: AGPL-3.0-only
"""Editable 16:9 slides and speaker notes assembled without remote assets or macros."""
import io
from html import escape
import math
import unicodedata
from zipfile import ZipFile, ZIP_DEFLATED

from .documents import NS, REL, XML, PALETTES, labels, refs, relationships, types
from .workshop import cut

P=NS+"presentationml/2006/main"
A=NS+"drawingml/2006/main"
ATTR=f'xmlns:a="{A}" xmlns:p="{P}" xmlns:r="{REL}"'
GROUP=('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
       '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
       '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')


def rgb(c):
    return '<a:solidFill><a:srgbClr val="'+c+'"/></a:solidFill>'


def theme_xml(pal):
    bg,fg,accent,muted,rule=pal
    names="dk1 lt1 dk2 lt2 accent1 accent2 accent3 accent4 accent5 accent6 hlink folHlink".split()
    colors=["101B26","FFFFFF","213442","F8F5EC",accent,muted,rule,"559ACB","4062A4","E59162","1556A8","6365A1"]
    scheme="".join(f'<a:{tag}><a:srgbClr val="{color}"/></a:{tag}>' for tag,color in zip(names,colors))
    fonts="".join(f'<a:{t}Font><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:{t}Font>'
                  for t in ("major","minor"))
    fill='<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    lines="".join(f'<a:ln w="{w}">{fill}<a:prstDash val="solid"/></a:ln>' for w in [6350,12700,19050])
    effects="<a:effectStyle><a:effectLst/></a:effectStyle>"*3
    return (XML+f'<a:theme xmlns:a="{A}" name="Jarvis"><a:themeElements><a:clrScheme name="Studio">{scheme}</a:clrScheme>'
            f'<a:fontScheme name="Studio">{fonts}</a:fontScheme><a:fmtScheme name="Studio"><a:fillStyleLst>{fill*3}</a:fillStyleLst>'
            f'<a:lnStyleLst>{lines}</a:lnStyleLst><a:effectStyleLst>{effects}</a:effectStyleLst>'
            f'<a:bgFillStyleLst>{fill*3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')


def measure(text):
    return sum(1.05 if unicodedata.east_asian_width(c) in "WF" else
               .32 if c in " iIlıtfr.,:;!'|" else .9 if c in "MWmw@%" else
               .69 if c.isupper() else .55 for c in text)


def lines_for(text,width,size):
    words=" ".join(text.split())
    lines=[]
    while words:
        line=""
        for char in words:
            if measure(line+char)*size > width*.96:
                break
            line+=char
        if len(line)<len(words) and " " in line and words[len(line)]!=" ":
            line=line[:line.rfind(" ")]
        n=max(1,len(line))
        lines.append(words[:n].strip())
        words=words[n:].strip()
    return lines


class Canvas:
    def __init__(self,theme):
        self.items=[]
        self.pal=PALETTES[theme]

    def shape(self,name,x,y,w,h,fill=None,body="",geom="rect"):
        idx=len(self.items)+2
        xf=(f'<a:xfrm><a:off x="{round(x*12700)}" y="{round(y*12700)}"/>'
            f'<a:ext cx="{round(w*12700)}" cy="{round(h*12700)}"/></a:xfrm>')
        color=rgb(fill) if fill else "<a:noFill/>"
        self.items.append(f'<p:sp><p:nvSpPr><p:cNvPr id="{idx}" name="{name} {idx}"/>'
                          f'<p:cNvSpPr txBox="{int(bool(body))}"/><p:nvPr/></p:nvSpPr><p:spPr>{xf}'
                          f'<a:prstGeom prst="{geom}"><a:avLst/></a:prstGeom>{color}'
                          '<a:ln><a:noFill/></a:ln></p:spPr>'+body+'</p:sp>')

    def text(self,name,text,x,y,w,h,size,color,bold=False,align="l",minimum=13):
        text=cut(text,520)
        while True:
            lines=lines_for(text,w,size)
            maxlines=max(1,int(h/(size*1.22)))
            if len(lines)<=maxlines or size<=minimum:
                break
            size-=1
        if len(lines)>maxlines:
            lines=lines[:maxlines]
            lines[-1]=lines[-1][:-2].rstrip()+"…"
        paragraphs=[]
        for line in lines:
            paragraphs.append(f'<a:p><a:pPr algn="{align}"><a:lnSpc><a:spcPts val="{round(size*119)}"/></a:lnSpc>'
                              '<a:spcBef><a:spcPts val="0"/></a:spcBef><a:spcAft><a:spcPts val="0"/></a:spcAft>'
                              f'<a:buNone/></a:pPr><a:r><a:rPr sz="{size*100}" b="{int(bold)}">{rgb(color)}'
                              '<a:latin typeface="Calibri"/></a:rPr><a:t>'+escape(line)+'</a:t></a:r></a:p>')
        body=('<p:txBody><a:bodyPr wrap="none" anchor="ctr" lIns="0" rIns="0" tIns="0" bIns="0">'
              '<a:noAutofit/></a:bodyPr><a:lstStyle/>'+"".join(paragraphs)+'</p:txBody>')
        self.shape(name,x,y,w,h,body=body)

    def render(self,slide,number,total):
        bg,fg,accent,muted,rule=self.pal
        self.shape("Accent",52,35,23,4,accent)
        self.text("Brand","HEX HELPER     /     JARVIS",86,25,400,24,12,muted,True)
        self.text("Page",f"{number:02}    /    {total:02}",725,25,181,24,13,muted,True,"r")
        if number==1:
            self.text("Title",slide["title"],52,86,596,202,48,fg,True,minimum=24)
            self.text("Abstract",slide["body"],54,300,579,146,21,muted,minimum=16)
            for i in range(31):
                amp=(.5+.5*math.sin(1.44*i+.03*i*i))**.61
                h=7+(math.sin(math.pi*i/30)**1.55)*(52+amp*192)
                self.shape("Voice",686+i*7.1,262-h/2,4.2,h,accent if i<22 else muted,geom="roundRect")
        else:
            self.text("Heading",slide["title"],52,61,850,102,36,fg,True,minimum=21)
            points=slide["points"]
            rh=293/max(len(points),1)
            for i,point in enumerate(points):
                y=173+i*rh
                self.shape("Rule",54,y,850,.8,rule)
                self.text("Number",f"{i+1:02}",55,y+4,56,rh-8,16,accent,True)
                self.text("Point",point,118,y+5,778,rh-10,23 if len(points)<4 else 20,fg,minimum=15)
        self.text("References",refs(slide),54,476,840,24,12,muted)
        self.shape("Track",54,506,850,2,rule)
        self.shape("Progress",54,506,850*number/total,2,accent)
        return (XML+f'<p:sld {ATTR}><p:cSld><p:bg><p:bgPr>{rgb(bg)}<a:effectLst/></p:bgPr></p:bg>'
                f'<p:spTree>{GROUP}'+''.join(self.items)+'</p:spTree></p:cSld><p:clrMapOvr>'
                '<a:masterClrMapping/></p:clrMapOvr></p:sld>')


def notes_xml(s):
    values=[s["notes"],s["body"],*s["points"],refs(s)]
    terms=dict.fromkeys(line.strip() for v in values for line in v.splitlines() if line.strip())
    body="".join("<a:p><a:r><a:t>"+escape(line)+"</a:t></a:r></a:p>" for line in terms) or "<a:p/>"
    return (XML+f'<p:notes {ATTR}><p:cSld><p:spTree>{GROUP}<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes"/>'
            '<p:cNvSpPr/><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/>{body}</p:txBody></p:sp></p:spTree></p:cSld>'
            '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>')


def slides(d):
    pages=[dict(title=d["title"],body=d["summary"],notes="",points=[],refs=[])]
    sections=d["sections"][:]
    if d["actions"]:
        sections.append(dict(title=labels(d)[1],body="",points=d["actions"],notes="",refs=[]))
    for section in sections:
        points=section["points"] or [section["body"]]
        for offset in range(0,len(points),4):
            suffix=f"  ·  {1+offset//4}" if len(points)>4 else ""
            pages.append(dict(section,title=section["title"]+suffix,points=points[offset:offset+4]))
    return pages


def pptx(d,theme):
    pages=slides(d)
    m='<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" '+ \
      ' '.join(f'accent{n}="accent{n}"' for n in range(1,7))+' hlink="hlink" folHlink="folHlink"/>'
    empty=f'<p:cSld><p:spTree>{GROUP}</p:spTree></p:cSld>'
    overrides={"ppt/presentation.xml":"presentationml.presentation.main",
               "ppt/slideMasters/slideMaster1.xml":"presentationml.slideMaster",
               "ppt/notesMasters/notesMaster1.xml":"presentationml.notesMaster",
               "ppt/slideLayouts/slideLayout1.xml":"presentationml.slideLayout","ppt/theme/theme1.xml":"theme"}
    buf=io.BytesIO()
    with ZipFile(buf,"w",compression=ZIP_DEFLATED) as z:
        def rels(path,pairs):
            z.writestr(path,relationships(pairs))
        def put(name,data):
            z.writestr("ppt/"+name+".xml",data)
        rels("_rels/.rels",[("officeDocument","ppt/presentation.xml")])
        put("theme/theme1",theme_xml(PALETTES[theme]))
        put("slideMasters/slideMaster1",XML+f'<p:sldMaster {ATTR}>{empty}{m}'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
        rels("ppt/slideMasters/_rels/slideMaster1.xml.rels",
             [("slideLayout","../slideLayouts/slideLayout1.xml"),("theme","../theme/theme1.xml")])
        put("slideLayouts/slideLayout1",XML+f'<p:sldLayout {ATTR} type="blank" preserve="1">{empty}</p:sldLayout>')
        rels("ppt/slideLayouts/_rels/slideLayout1.xml.rels",[("slideMaster","../slideMasters/slideMaster1.xml")])
        put("notesMasters/notesMaster1",XML+f'<p:notesMaster {ATTR}>{empty}{m}</p:notesMaster>')
        rels("ppt/notesMasters/_rels/notesMaster1.xml.rels",[("theme","../theme/theme1.xml")])
        links=[("slideMaster","slideMasters/slideMaster1.xml"),("notesMaster","notesMasters/notesMaster1.xml")]
        ids=[]
        for i,s in enumerate(pages,1):
            ids.append(f'<p:sldId id="{255+i}" r:id="rId{i+2}"/>')
            links.append(("slide",f"slides/slide{i}.xml"))
            overrides[f"ppt/slides/slide{i}.xml"]="presentationml.slide"
            overrides[f"ppt/notesSlides/notesSlide{i}.xml"]="presentationml.notesSlide"
            put(f"slides/slide{i}",Canvas(theme).render(s,i,len(pages)))
            put(f"notesSlides/notesSlide{i}",notes_xml(s))
            rels(f"ppt/slides/_rels/slide{i}.xml.rels",
                 [("slideLayout","../slideLayouts/slideLayout1.xml"),("notesSlide",f"../notesSlides/notesSlide{i}.xml")])
            rels(f"ppt/notesSlides/_rels/notesSlide{i}.xml.rels",
                 [("notesMaster","../notesMasters/notesMaster1.xml"),("slide",f"../slides/slide{i}.xml")])
        rels("ppt/_rels/presentation.xml.rels",links)
        put("presentation",XML+f'<p:presentation {ATTR}><p:sldMasterIdLst>'
            '<p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            '<p:notesMasterIdLst><p:notesMasterId r:id="rId2"/></p:notesMasterIdLst><p:sldIdLst>'+
            ''.join(ids)+'</p:sldIdLst><p:sldSz cx="12192000" cy="6858000" type="screen16x9"/>'
            '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
        z.writestr("[Content_Types].xml",types(overrides))
    return buf.getvalue()
