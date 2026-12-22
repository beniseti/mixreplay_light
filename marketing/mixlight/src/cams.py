"""Prueba de cámaras: python cams.py → build/cams.jpg"""
import sys, math; sys.path.insert(0,'.')
import render
from playwright.sync_api import sync_playwright
from reels import orbit
C={"disco":[orbit((7,1.6,3.5),17,24),orbit((7,1.8,2),11,12),orbit((7,1.8,2.5),13,18,35)],
"club":[orbit((11,2.2,7),25,26),orbit((11,2.2,5),16,14),orbit((11,2.2,6),19,20,35)],
"rave":[orbit((13,2.5,6),25,18),orbit((13,2.6,4),16,8),orbit((13,2.5,5),20,14,35)],
"room":[orbit((1.75,1,1.4),5.4,30),orbit((1.75,1.15,1),4.2,16),orbit((1.75,1.05,1.3),5,25,32)]}
with sync_playwright() as pw:
    fs=[]
    for st,cs in C.items():
        b,p=render.open_page(pw,(720,1280))
        reel,dur,_=render.resolve({"track":"warehouse","key":"5A","segments":[{"beats":(281,290.15),"stage":st,"cam":(cs[0],cs[0])}],"texts":[]})
        p.evaluate("r=>setup(r)",reel)
        for i,c in enumerate(cs):
            p.evaluate("([d,c])=>{R.segments[0].cam=[c,c];const n=Math.ceil(d*20);if(!window.__k){for(let i=0;i<=n;i++)frame(d*i/n);window.__k=1}else frame(d)}",[dur,c])
            f=f"build/cam_{st}{i}.png";p.screenshot(path=f);fs.append(f)
        b.close()
import subprocess;subprocess.run([sys.executable,"sheet.py","build/cams.jpg","300",*fs])
