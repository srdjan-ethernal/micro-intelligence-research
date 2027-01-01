"""Render original diagrams and existing Kokoro speech. No model training."""
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import textwrap
import wave

from lessons import LESSONS, SOURCES

ROOT = Path(__file__).parent
OUT = ROOT / 'dist'
WORK = ROOT / 'build'
VOICE = 'af_heart'
RATE = 24000

def command(*args):
    subprocess.run([str(a) for a in args], check=True)

def timestamp(seconds):
    ms = round(seconds * 1000)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}'

def captions(scenes, timings, language):
    lines = ['WEBVTT', '']
    for sc, (start, end) in zip(scenes, timings):
        words = sc[language].split()
        chunks = [words[i:i+11] for i in range(0, len(words), 11)]
        cursor = start
        for chunk in chunks:
            stop = cursor + (end-start) * len(chunk) / len(words)
            lines += [f'{timestamp(cursor)} --> {timestamp(stop)}', ' '.join(chunk), '']
            cursor = stop
    return '\n'.join(lines)

def validate():
    assert len(LESSONS) == 3
    for lesson in LESSONS:
        assert len(lesson['scenes']) >= 8
        for sc in lesson['scenes']:
            assert sc['en'] and sc['sr'] and len(sc['labels']) == 3
            assert set(sc['sources']) <= SOURCES.keys()
            assert sc['status'] in {'established', 'research', 'proposal', 'forecast'}
            if sc['status'] == 'forecast':
                assert 'forecast' in sc['en'].lower()

def frame(lesson, sc, index, stage, target):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new('RGB', (1280, 720), '#08111f')
    d = ImageDraw.Draw(im)
    regular = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    bold = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
    def font(size, strong=False):
        return ImageFont.truetype(bold if strong else regular, size)
    def text(x,y,s,size=24,color='#e7efff',strong=False):
        d.text((x,y),s,font=font(size,strong),fill=color)
    def centered(box, s, size=24, color='#e7efff'):
        x,y,w,h = box
        rows = textwrap.wrap(s, width=max(10,int(w/(size*.59))))
        for i,row in enumerate(rows):
            length=d.textlength(row,font=font(size,True))
            text(x+(w-length)/2,y+(h-len(rows)*size*1.35)/2+i*size*1.35,row,size,color,True)
    accent = '#ffcf76' if sc['status']=='forecast' else '#6de6c8'
    text(60,30,'MICRO / INTELLIGENCE',18,accent,True)
    text(960,30,sc['status'].upper(),16,accent,True)
    text(60,88,sc['title'],44,strong=True)
    text(60,155,f"{lesson['id'][:2]}  /  {lesson['title']}     •     {index+1:02} / {len(lesson['scenes']):02}",19,'#9baecb')
    d.rounded_rectangle((40,218,1240,503),radius=22,fill='#111f34',outline='#263c57',width=2)
    boxes=[(80,305,320,105),(480,305,320,105),(880,305,320,105)]
    active=min(2,int(stage*3))
    for i,(x,y,w,h) in enumerate(boxes):
        d.rounded_rectangle((x,y,x+w,y+h),radius=16,fill='#20394b' if i==active else '#15263d',outline=accent if i==active else '#36506c',width=3)
        centered((x,y,w,h),sc['labels'][i],24,accent if i==active else '#e7efff')
        if i < 2:
            xx=x+w+10
            d.line((xx,355,xx+55,355),fill=accent,width=4)
            d.polygon([(xx+55,355),(xx+43,347),(xx+43,363)],fill=accent)
    kind=sc['kind']
    if kind in {'recurrent','recursive','latent','memory','training','adapters'}:
        d.line([(640,305),(640,254),(1040,254),(1040,305)],fill=accent,width=3)
        text(720,264,'REPEAT / UPDATE' if kind!='memory' else 'WRITE / READ',16,accent)
    elif kind=='attention':
        for i in range(6):
            for j in range(6):
                x=542+j*29; y=235+i*9
                d.rectangle((x,y,x+22,y+6),fill=accent if (i+j+int(stage*8))%3==0 else '#304b68')
    elif kind=='experts':
        for i in range(6):
            xx=490+i*48
            d.ellipse((xx,242,xx+25,267),fill=accent if i in {int(stage*5),int(stage*5+2)%6} else '#36506c')
        text(485,444,'Sparse activation ≠ a clean subject switch',18,'#9baecb')
    elif kind=='diffusion':
        for i in range(14):
            xx=335+i*43
            d.rounded_rectangle((xx,247,xx+30,280),radius=4,fill=accent if i/14<stage else '#36506c')
    elif kind=='network':
        for i in range(18):
            xx=180+i*54
            yy=255+int(12*math.sin(i+stage*6))
            d.ellipse((xx,yy,xx+10,yy+10),fill=accent if i%3==active else '#36506c')
    elif kind=='compression':
        text(290,446,'Precision             Structure             Student model',18,'#9baecb')
    elif kind=='retrieval':
        text(420,446,'Fresh evidence + learned capability + verification',18,'#9baecb')
    elif kind=='forecast':
        text(430,446,'2027 SCENARIO — NOT AN ESTABLISHED FACT',16,accent,True)
    # The headline takeaway stays readable; optional subtitles are separate VTT tracks.
    takeaway=sc['en'].split('. ')[0].rstrip('.')+'.'
    for i,row in enumerate(textwrap.wrap(takeaway,83)):
        text(65,539+i*34,row,25)
    text(65,646,'SOURCES  '+ '  ·  '.join(sc['sources']),14,'#9baecb')
    text(65,676,'Research snapshot 2027-01-01  /  Kokoro af_heart  /  No training performed',13,'#7d91ad')
    progress=(index+stage)/len(lesson['scenes'])
    d.rectangle((0,714,1280*progress,719),fill=accent)
    im.save(target)

def render():
    import numpy as np
    import soundfile as sf
    import torch
    from kokoro import KPipeline
    torch.set_num_threads(2)
    pipeline=KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M')
    media=OUT/'media'; media.mkdir(parents=True,exist_ok=True)
    WORK.mkdir(exist_ok=True)
    manifest=[]
    for lesson in LESSONS:
        work=WORK/lesson['id']; work.mkdir(exist_ok=True)
        samples=[]; timings=[]; timeline=[]; cursor=0.0
        for i,sc in enumerate(lesson['scenes']):
            digest=hashlib.sha256((sc['en']+VOICE).encode()).hexdigest()[:14]
            cache=work/f'{i:02}-{digest}.wav'
            if cache.exists():
                speech,rate=sf.read(cache,dtype='float32'); assert rate==RATE
            else:
                chunks=[]
                for result in pipeline(sc['en'],voice=VOICE,speed=1.0):
                    if result.audio is not None:
                        chunks.append(result.audio.numpy())
                assert chunks, f'No narration for {sc["title"]}'
                speech=np.concatenate(chunks)
                sf.write(cache,speech,RATE,subtype='PCM_16')
            speech=np.concatenate([np.zeros(int(RATE*.2)),speech,np.zeros(int(RATE*.45))])
            duration=len(speech)/RATE
            assert duration>5 and np.max(np.abs(speech))>.01
            samples.append(speech); timings.append((cursor,cursor+duration))
            for state in range(12):
                path=work/f'{i:02}-{state:02}.png'
                frame(lesson,sc,i,state/12,path)
                timeline += [f"file '{path.resolve().as_posix()}'",f'duration {duration/12:.8f}']
            cursor+=duration
            print(f'{lesson["id"]} scene {i+1}: {duration:.1f}s',flush=True)
        timeline.append(timeline[-2])
        (work/'frames.txt').write_text('\n'.join(timeline),encoding='utf-8')
        sf.write(work/'narration.wav',np.concatenate(samples),RATE,subtype='PCM_16')
        mp4=media/f'{lesson["id"]}.mp4'
        command('ffmpeg','-hide_banner','-loglevel','warning','-y','-f','concat','-safe','0','-i',work/'frames.txt','-i',work/'narration.wav','-vf','fps=24,format=yuv420p','-c:v','libx264','-threads','2','-preset','veryfast','-crf','23','-c:a','aac','-b:a','128k','-t',f'{cursor:.6f}','-movflags','+faststart',mp4)
        frame(lesson,lesson['scenes'][0],0,0.1,media/f'{lesson["id"]}.png')
        for language in ('en','sr'):
            (media/f'{lesson["id"]}.{language}.vtt').write_text(captions(lesson['scenes'],timings,language),encoding='utf-8')
        probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(mp4)]))
        video=next(s for s in probe['streams'] if s['codec_type']=='video')
        audio=next(s for s in probe['streams'] if s['codec_type']=='audio')
        assert (video['width'],video['height'])==(1280,720)
        assert abs(float(probe['format']['duration'])-cursor)<1
        assert audio['codec_name']=='aac' and video['codec_name']=='h264'
        manifest.append(dict(id=lesson['id'],duration=round(cursor,2),bytes=mp4.stat().st_size,voice=VOICE,scenes=[dict(title=s['title'],start=round(t[0],2),end=round(t[1],2)) for s,t in zip(lesson['scenes'],timings)],sha256=hashlib.sha256(mp4.read_bytes()).hexdigest()))
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return manifest

if __name__=='__main__':
    validate()
    if '--validate' in __import__('sys').argv:
        print('Validated 3 lessons, all source references and forecast labels.')
    else:
        render()
        from site_builder import build_site
        build_site()
