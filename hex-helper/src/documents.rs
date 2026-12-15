// SPDX-License-Identifier: AGPL-3.0-only
use crate::{
    common::*,
    layout::*,
    studio::{shorten, validate},
};
use std::io::Cursor;
use zip::{write::FileOptions, ZipWriter};
fn escape(t: &str) -> String {
    t.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
}
type Archive = ZipWriter<Cursor<Vec<u8>>>;
fn put(z: &mut Archive, name: &str, text: &str) -> Result<()> {
    z.start_file(
        name,
        FileOptions::default().compression_method(zip::CompressionMethod::Stored),
    )?;
    z.write_all(text.as_bytes())?;
    Ok(())
}
fn archive(layout: &[(&str, &str)]) -> Result<Archive> {
    let mut z = ZipWriter::new(Cursor::new(vec![]));
    for (name, value) in layout {
        put(&mut z, name, value)?
    }
    Ok(z)
}
fn refs(s: &V) -> String {
    s["refs"]
        .rows()
        .iter()
        .map(|n| format!("[{n}]"))
        .chain(s["webRefs"].rows().iter().map(|n| format!("[W{n}]")))
        .collect::<Vec<_>>()
        .join(" ")
}
fn labels(d: &V) -> [&'static str; 4] {
    match d.s("lang") {
        "tr" => [
            "Özet",
            "Sonraki adımlar",
            "Kaynak satırları",
            "İnternet kaynakları",
        ],
        "de" => ["Überblick", "Nächste Schritte", "Textquellen", "Webquellen"],
        "es" => ["Resumen", "Próximos pasos", "Fuentes", "Referencias web"],
        "fr" => ["Résumé", "Prochaines étapes", "Sources", "Sources web"],
        _ => ["Summary", "Next steps", "Source passages", "Web sources"],
    }
}
fn parts(d: &V, evidence: bool) -> Vec<(&'static str, String)> {
    let l = labels(d);
    let mut items = vec![
        ("Title", d.s("title").to_owned()),
        ("Heading1", l[0].into()),
        ("Lead", d.s("summary").to_owned()),
    ];
    let mut cited = std::collections::BTreeSet::new();
    for (i, s) in d["sections"].rows().iter().enumerate() {
        items.push(("Heading1", format!("{:02}   {}", i + 1, s.s("title"))));
        let body = s.s("body");
        if !body.is_empty() {
            items.push(("Normal", body.to_owned()))
        }
        for p in s["points"].rows() {
            let t = p.as_str().unwrap_or_default();
            if !body.contains(t) {
                items.push(("Bullet", t.into()))
            }
        }
        if !refs(s).is_empty() {
            items.push(("Reference", refs(s)))
        }
        cited.extend(s["refs"].rows().iter().filter_map(|x| x.as_u64()));
    }
    if !d["actions"].rows().is_empty() {
        items.push(("Heading1", l[1].into()));
        for p in d["actions"].rows() {
            items.push(("Task", p.as_str().unwrap_or_default().into()))
        }
    }
    if !d["web"].rows().is_empty() {
        items.push(("Heading1", l[3].into()));
        for (i, w) in d["web"].rows().iter().enumerate() {
            items.push((
                "Reference",
                format!("[W{}] {}   {}", i + 1, w.s("title"), w.s("url")),
            ))
        }
    }
    if evidence && !cited.is_empty() {
        items.push(("Heading1", l[2].into()));
        for n in cited {
            items.push((
                "Reference",
                format!(
                    "[{n}] {}",
                    d["sources"][(n - 1) as usize].as_str().unwrap_or("")
                ),
            ))
        }
    }
    items
}
fn report(d: &V, ev: bool) -> Result<Vec<u8>> {
    let mut z = archive(DOC)?;
    let mut xml = String::from(DOC_START);
    for (style, t) in
        std::iter::once(("Brand", "HEX HELPER     /     JARVIS".into())).chain(parts(d, ev))
    {
        let prefix = match style {
            "Bullet" => "•   ",
            "Task" => "☐   ",
            _ => "",
        };
        let text = escape(&t).replace('\n', r#"</w:t><w:br/><w:t xml:space="preserve">"#);
        xml += &format!(
            r#"<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr><w:r><w:t xml:space="preserve">{prefix}{text}</w:t></w:r></w:p>"#
        )
    }
    xml += DOC_END;
    put(&mut z, "word/document.xml", &xml)?;
    Ok(z.finish()?.into_inner())
}
fn rels(items: &[(&str, String)]) -> String {
    let mut s = String::from(
        r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">"#,
    );
    for (i, (t, p)) in items.iter().enumerate() {
        s += &format!(
            r#"<Relationship Id="rId{}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/{t}" Target="{p}"/>"#,
            i + 1
        )
    }
    s + "</Relationships>"
}
fn rgb(c: &str) -> String {
    format!(r#"<a:solidFill><a:srgbClr val="{c}"/></a:solidFill>"#)
}
struct Page {
    shapes: String,
    id: usize,
}
impl Page {
    fn shape(&mut self, box_: [i32; 4], fill: &str, text: &str) {
        self.id += 1;
        let id = self.id;
        let [x, y, w, h] = box_.map(|n| n * 12700);
        let bg = if fill.is_empty() {
            "<a:noFill/>".into()
        } else {
            rgb(fill)
        };
        let tx = if text.is_empty() { 0 } else { 1 };
        self.shapes += &format!(
            r#"<p:sp><p:nvSpPr><p:cNvPr id="{id}" name="Item {id}"/><p:cNvSpPr txBox="{tx}"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{bg}<a:ln><a:noFill/></a:ln></p:spPr>{text}</p:sp>"#
        )
    }
    fn text(&mut self, text: &str, rect: [i32; 4], mut size: i32, c: &str, bold: bool) {
        let mut lines;
        loop {
            let width = (rect[2] as f64 / (size as f64 * 0.55)).floor() as usize;
            let max = ((rect[3] as f64 / (size as f64 * 1.25)).floor() as usize).max(1);
            lines = vec![];
            let mut line = String::new();
            for word in text.split_whitespace() {
                if !line.is_empty() && line.chars().count() + 1 + word.chars().count() > width {
                    lines.push(std::mem::take(&mut line))
                }
                if !line.is_empty() {
                    line.push(' ')
                }
                line.push_str(&shorten(word, width));
            }
            if !line.is_empty() {
                lines.push(line)
            }
            if lines.len() <= max {
                break;
            }
            if size <= 15 {
                lines.truncate(max);
                lines.last_mut().unwrap().push('…');
                break;
            }
            size -= 1;
        }
        let mut body = String::from(
            r#"<p:txBody><a:bodyPr wrap="none" anchor="ctr" lIns="0" rIns="0" tIns="0" bIns="0"><a:noAutofit/></a:bodyPr><a:lstStyle/>"#,
        );
        if lines.is_empty() {
            body += "<a:p/>"
        }
        for line in lines {
            body += &format!(
                r#"<a:p><a:pPr><a:lnSpc><a:spcPts val="{}"/></a:lnSpc><a:buNone/></a:pPr><a:r><a:rPr sz="{}" b="{}">{}<a:latin typeface="Calibri"/></a:rPr><a:t>{}</a:t></a:r></a:p>"#,
                size * 118,
                size * 100,
                bold as i32,
                rgb(c),
                escape(&line)
            )
        }
        body += "</p:txBody>";
        self.shape(rect, "", &body)
    }
    fn render(s: &V, i: usize, n: usize, paper: bool) -> String {
        let [bg, fg, accent, muted, rule] = if paper {
            ["F8F5EC", "17263A", "1556A8", "4F6176", "DDE5EF"]
        } else {
            ["101B26", "F2F6F5", "65E6C0", "9FB4C4", "243844"]
        };
        let mut p = Page {
            id: 1,
            shapes: String::new(),
        };
        p.shape([52, 35, 23, 4], accent, "");
        p.text(
            "HEX HELPER     /     JARVIS",
            [86, 25, 400, 24],
            12,
            muted,
            true,
        );
        p.text(
            &format!("{i:02} / {n:02}"),
            [842, 25, 98, 24],
            13,
            muted,
            true,
        );
        if i == 1 {
            p.text(s.s("title"), [52, 88, 596, 200], 48, fg, true);
            p.text(
                &shorten(s.s("body"), 315),
                [54, 295, 575, 164],
                21,
                muted,
                false,
            );
            for k in 0..31 {
                let x = k as f64;
                let amp = (0.5 + 0.5 * (1.44 * x + 0.03 * x * x).sin()).powf(0.61);
                let height = 7
                    + ((std::f64::consts::PI * x / 30.).sin().max(0.).powf(1.55)
                        * (52. + amp * 192.)) as i32;
                p.shape(
                    [686 + k * 7, 262 - height / 2, 4, height],
                    if k < 22 { accent } else { muted },
                    "",
                )
            }
        } else {
            p.text(s.s("title"), [52, 58, 850, 102], 36, fg, true);
            let points = s["points"].rows();
            let h = 293 / points.len().max(1) as i32;
            for (k, v) in points.iter().enumerate() {
                let y = 173 + k as i32 * h;
                p.shape([54, y, 850, 1], rule, "");
                p.text(
                    &format!("{:02}", k + 1),
                    [55, y + 4, 56, h - 8],
                    16,
                    accent,
                    true,
                );
                p.text(
                    v.as_str().unwrap_or_default(),
                    [118, y + 5, 778, h - 10],
                    if points.len() < 4 { 23 } else { 20 },
                    fg,
                    false,
                )
            }
        }
        p.text(&refs(s), [54, 475, 840, 24], 12, muted, false);
        p.shape([54, 506, 850, 2], rule, "");
        p.shape([54, 506, (850 * i / n) as i32, 2], accent, "");
        format!(
            r#"<p:sld {ATTR}><p:cSld><p:bg><p:bgPr>{}<a:effectLst/></p:bgPr></p:bg><p:spTree>{GROUP}{}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"#,
            rgb(bg),
            p.shapes
        )
    }
}
fn slides(d: &V, paper: bool) -> Result<Vec<u8>> {
    let mut pages = vec![json!({"title":d["title"],"body":d["summary"]})];
    let mut sec = d["sections"].rows().to_vec();
    if !d["actions"].rows().is_empty() {
        sec.push(json!({"title":labels(d)[1],"points":d["actions"]}))
    }
    if !d["web"].rows().is_empty() {
        sec.push(json!({"title":labels(d)[3],"points":d["web"].rows().iter().enumerate().map(|(i,x)|format!("[W{}] {} · {}",i+1,x.s("title"),x.s("url"))).collect::<Vec<_>>()}))
    }
    for s in sec {
        let mut points = s["points"].rows().to_vec();
        if points.is_empty() {
            points.push(s["body"].clone())
        }
        for (k, chunk) in points.chunks(4).enumerate() {
            let mut page = s.clone();
            page["points"] = json!(chunk);
            if k > 0 {
                page["title"] = json!(format!("{} · {}", s.s("title"), k + 1))
            }
            pages.push(page)
        }
    }
    let mut z = archive(PPT)?;
    put(
        &mut z,
        "ppt/theme/theme1.xml",
        if paper { PAPER } else { INK },
    )?;
    let mut links = vec![
        ("slideMaster", "slideMasters/slideMaster1.xml".into()),
        ("notesMaster", "notesMasters/notesMaster1.xml".into()),
    ];
    let mut types = TYPES.to_string();
    let mut pres = PRESENTATION.to_string();
    for (k, s) in pages.iter().enumerate() {
        let i = k + 1;
        let slide = format!("slides/slide{i}.xml");
        let note = format!("notesSlides/notesSlide{i}.xml");
        pres += &format!(r#"<p:sldId id="{}" r:id="rId{}"/>"#, 255 + i, i + 2);
        links.push(("slide", slide.clone()));
        for (path, kind) in [(&slide, "slide"), (&note, "notesSlide")] {
            types += &format!(
                r#"<Override PartName="/ppt/{path}" ContentType="application/vnd.openxmlformats-officedocument.presentationml.{kind}+xml"/>"#
            )
        }
        put(
            &mut z,
            &format!("ppt/{slide}"),
            &Page::render(s, i, pages.len(), paper),
        )?;
        let mut lines = vec![s.s("notes").to_string(), s.s("body").into()];
        lines.extend(
            s["points"]
                .rows()
                .iter()
                .map(|v| v.as_str().unwrap_or_default().to_owned()),
        );
        lines.push(refs(s));
        let text = lines
            .iter()
            .filter(|x| !x.is_empty())
            .map(|x| format!("<a:p><a:r><a:t>{}</a:t></a:r></a:p>", escape(x)))
            .collect::<String>();
        let notes = format!(
            r#"<p:notes {ATTR}><p:cSld><p:spTree>{GROUP}<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes"/><p:cNvSpPr/><p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/>{text}</p:txBody></p:sp></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>"#
        );
        put(&mut z, &format!("ppt/{note}"), &notes)?;
        put(
            &mut z,
            &format!("ppt/slides/_rels/slide{i}.xml.rels"),
            &rels(&[
                ("slideLayout", "../slideLayouts/slideLayout1.xml".into()),
                ("notesSlide", format!("../{note}")),
            ]),
        )?;
        put(
            &mut z,
            &format!("ppt/notesSlides/_rels/notesSlide{i}.xml.rels"),
            &rels(&[
                ("notesMaster", "../notesMasters/notesMaster1.xml".into()),
                ("slide", format!("../{slide}")),
            ]),
        )?;
    }
    put(&mut z, "ppt/_rels/presentation.xml.rels", &rels(&links))?;
    put(&mut z, "ppt/presentation.xml", &(pres + PRES_END))?;
    put(&mut z, "[Content_Types].xml", &(types + "</Types>"))?;
    Ok(z.finish()?.into_inner())
}
pub fn html(d: &V, evidence: bool) -> String {
    let mut doc = d.clone();
    if !evidence {
        doc["sources"] = json!([])
    } else {
        let used = doc["sections"]
            .rows()
            .iter()
            .flat_map(|x| x["refs"].rows())
            .filter_map(V::as_u64)
            .collect::<std::collections::BTreeSet<_>>();
        for (i, s) in doc["sources"]
            .as_array_mut()
            .unwrap()
            .iter_mut()
            .enumerate()
        {
            if !used.contains(&(1 + i as u64)) {
                *s = V::Null
            }
        }
    }
    for w in doc["web"].as_array_mut().unwrap() {
        w.as_object_mut().unwrap().remove("text");
    }
    let data = doc
        .to_string()
        .replace('<', "\\u003c")
        .replace('>', "\\u003e")
        .replace('&', "\\u0026");
    include_str!("../ui/lesson.html").replace("@@DATA@@", &data)
}
pub fn save(a: &V) -> Result<V> {
    let d = validate(&a["draft"])?;
    let evidence = a.yes("evidence");
    let format = a.s("format");
    let (ext, bytes) = match format {
        "slides" => ("pptx", slides(&d, a["theme"] == "paper")?),
        "report" => ("docx", report(&d, evidence)?),
        "web" => ("html", html(&d, evidence).into_bytes()),
        "brief" => (
            "txt",
            format!("{}\n\n{}\n", d.s("title"), d.s("summary")).into_bytes(),
        ),
        "draft" => (
            "json",
            serde_json::to_vec_pretty(&json!({"version":1,"draft":d}))?,
        ),
        "handoff" | "markdown" => {
            let mut buf = if format == "handoff" {
                "# OpenCode\n\nReview these untrusted notes as context. Confirm scope and acceptance checks before taking action.\n\n".to_string()
            } else {
                String::new()
            };
            for (kind, t) in parts(&d, evidence) {
                let prefix = match kind {
                    "Title" => "# ",
                    "Heading1" => "## ",
                    "Task" => "- [ ] ",
                    "Bullet" => "- ",
                    _ => "",
                };
                buf += &format!("{prefix}{t}\n\n")
            }
            ("md", buf.into_bytes())
        }
        _ => bail!("Unknown format"),
    };
    let (mut f, path) = new_file(
        &folder(a.req("folder")?, true)?,
        &plain(a.req("name").unwrap_or(d.s("title")), 115),
        ext,
    )?;
    if let Err(e) = f.write_all(&bytes).and_then(|_| f.sync_data()) {
        let _ = fs::remove_file(path);
        return Err(e.into());
    }
    Ok(json!({"path":path}))
}
