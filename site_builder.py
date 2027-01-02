"""Static accessible research site; no API keys or remote runtime services."""
from html import escape as e
import json
from pathlib import Path
from lessons import LESSONS, SOURCES, NOTES

ROOT=Path(__file__).parent
OUT=ROOT/'dist'
REPO='https://github.com/srdjan-ethernal/micro-intelligence-research'

def build_site():
    OUT.mkdir(exist_ok=True)
    manifest=json.loads((OUT/'manifest.json').read_text()) if (OUT/'manifest.json').exists() else []
    metadata={x['id']:x for x in manifest}
    cards=[]
    for n,lesson in enumerate(LESSONS,1):
        slug=lesson['id']; meta=metadata.get(slug,{})
        duration=int(meta.get('duration',0)); length=f'{duration//60}:{duration%60:02}' if duration else 'Rendering'
        chapters=''.join(f'<button class="chapter" data-video="v{n}" data-time="{s["start"]}"><span>{int(s["start"])//60}:{int(s["start"])%60:02}</span>{e(s["title"])}</button>' for s in meta.get('scenes',[]))
        transcripts=[]
        for language,label in [('en','English transcript'),('sr','Srpski transkript')]:
            paragraphs=[]
            for sc in lesson['scenes']:
                refs=' '.join(f'<a href="#source-{sid}">{e(sid)}</a>' for sid in sc['sources'])
                paragraphs.append(f'<h4>{e(sc["title"])}</h4><p>{e(sc[language])}</p><p class="refs">{e(sc["status"])} · {refs}</p>')
            transcripts.append(f'<details lang="{language}"><summary>{label}</summary>{"".join(paragraphs)}</details>')
            (OUT/f'{slug}.{language}.txt').write_text('\n\n'.join(sc['title']+'\n'+sc[language] for sc in lesson['scenes']),encoding='utf-8')
        cards.append(f'''<article class="lesson" id="{slug}"><div class="lesson-heading"><div class="number">0{n}</div><div><p class="eyebrow">EXPLAINER / {length}</p><h2>{e(lesson['title'])}</h2><p lang="sr" class="sr-title">{e(lesson['sr_title'])}</p><p>{e(lesson['subtitle'])}</p></div></div>
        <video id="v{n}" controls preload="metadata" playsinline poster="media/{slug}.png" aria-label="{e(lesson['title'])}"><source src="media/{slug}.mp4" type="video/mp4"><track kind="subtitles" src="media/{slug}.sr.vtt" srclang="sr" label="Srpski" default><track kind="subtitles" src="media/{slug}.en.vtt" srclang="en" label="English">Your browser does not support HTML video. Use the MP4 link below.</video>
        <div class="links"><a href="media/{slug}.mp4" download>Download MP4 ↗</a><a href="media/{slug}.sr.vtt" download>SR subtitles</a><a href="media/{slug}.en.vtt" download>EN subtitles</a><a href="{slug}.en.txt" download>EN script</a><a href="{slug}.sr.txt" download>SR script</a></div>
        <details><summary>Chapters / Poglavlja</summary><div class="chapters">{chapters}</div></details>{''.join(transcripts)}</article>''')
    sources=''.join(f'<li id="source-{sid}"><span class="tag">{e(sid)}</span><a href="{e(url)}">{e(title)} ↗</a><small>{e(year)}</small></li>' for sid,(title,url,year) in SOURCES.items())
    notes=''.join(f'<div class="note"><h3>{e(title)}</h3><p>{e(body)}</p></div>' for title,body in NOTES)
    page=f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="description" content="Three research explainers on frontier AI, alternative architectures and training for 2027. Kokoro af_heart English narration with Serbian subtitles."><meta name="theme-color" content="#08111f"><title>Micro Intelligence — Research Explained</title><link rel="stylesheet" href="style.css"></head><body>
    <a class="skip" href="#videos">Skip to videos</a><header><a class="brand" href="#">MICRO<span>/</span>INTELLIGENCE</a><nav aria-label="Main"><a href="#videos">Films</a><a href="#research">Research notes</a><a href="#sources">Sources</a><a href="{REPO}">GitHub ↗</a></nav></header>
    <main><section class="hero"><p class="eyebrow">RESEARCH SERIES · 01 JANUARY 2027</p><h1>How small can<br><em>intelligence</em> get?</h1><p class="intro">Understand the machinery before redesigning it. Three narrated films explore what can be removed, what is changing, and what a small team may need next.</p><p class="serbian" lang="sr">Tri videa za razumevanje modela i planiranje malog specijaliste sa spoljnom bazom znanja.</p><div class="pills"><span>English · Kokoro af_heart</span><span>Srpski titlovi</span><span>Research only · No training</span></div><a class="primary" href="#videos">Watch the series ↓</a><div class="hero-art" aria-hidden="true"><div class="orbit o1"></div><div class="orbit o2"></div><div class="orbit o3"></div><div class="core">FACTS<br><b>↕</b><br>REASONING</div></div></section>
    <div class="evidence"><strong>Read the evidence correctly.</strong> Public model designs are examples, not disclosures of proprietary internals. Research results are task-specific. The 2027 outlook is explicitly a forecast. This series reports no new model experiments.</div>
    <section id="videos" aria-label="Three explainer videos">{''.join(cards)}</section>
    <section id="research"><p class="eyebrow">THE QUESTION BEHIND THE FILMS</p><h2>A small reasoner.<br>A fresh evidence base.</h2><div class="notes">{notes}</div><div class="table-wrap"><table><caption>What can actually be changed?</caption><thead><tr><th>Part or method</th><th>What changes</th><th>Practical limit</th></tr></thead><tbody><tr><td>Tools and retrieval</td><td>Application capabilities</td><td>Can be configured; retrieval quality becomes part of the system.</td></tr><tr><td>Unused modalities</td><td>Input paths</td><td>May be omitted if the architecture and implementation support it.</td></tr><tr><td>Context / KV cache</td><td>Runtime memory</td><td>Does not shrink the stored model weights.</td></tr><tr><td>Quantization</td><td>Numerical precision</td><td>Quality and hardware support must be checked.</td></tr><tr><td>Structured pruning</td><td>Network structure</td><td>Usually needs recovery training and task evaluation.</td></tr><tr><td>Distillation</td><td>Student model behavior</td><td>Requires training; transfers only some teacher capabilities.</td></tr><tr><td>“Remove general knowledge”</td><td>No clean switch exists</td><td>Knowledge and reasoning share learned representations.</td></tr></tbody></table></div></section>
    <section id="sources"><p class="eyebrow">PRIMARY PAPERS & IMPLEMENTATION</p><h2>Follow the sources.</h2><p>Checked for this research snapshot. Publication dates are not claims of production readiness. Forecasts and design recommendations are our synthesis.</p><ol class="sources">{sources}</ol></section>
    </main><footer><p>Research explained · English narration synthesized with the requested Kokoro <strong>af_heart</strong> voice. Original diagrams. No music.</p><p>No model training is performed by this repository. The build runs existing speech synthesis and video rendering only.</p><a href="{REPO}">Source code, scripts and reproducible media build ↗</a> · <a href="manifest.json">Media manifest</a></footer><script src="app.js"></script></body></html>'''
    (OUT/'index.html').write_text(page,encoding='utf-8')
    for name in ('style.css','app.js'):
        (OUT/name).write_text((ROOT/name).read_text(encoding='utf-8'),encoding='utf-8')
    (OUT/'.nojekyll').touch()
    # The workbench exports reviewed symbolic fixtures only. No language model is run.
    import tempfile, shutil
    from prototype.micro_reasoner.exporter import export_fixture_demo
    with tempfile.TemporaryDirectory() as temp:
        destination=Path(temp)/'workbench'
        export_fixture_demo(destination)
        shutil.copytree(destination,OUT/'workbench',dirs_exist_ok=True)
    page=(OUT/'index.html').read_text(encoding='utf-8')
    page=page.replace(f'<a href="{REPO}">GitHub ↗</a>',f'<a href="workbench/">Workbench ↗</a><a href="{REPO}">GitHub ↗</a>',1)
    (OUT/'index.html').write_text(page,encoding='utf-8')

if __name__=='__main__': build_site()
