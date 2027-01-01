"""Deterministic, API-free render templates shared by Video Director pipelines."""

from __future__ import annotations

import json


STICKMAN_STYLES = {
    "classic_bw": ("#17191f", "#f5f1e8", "#18c2d1", "#ffffff"),
    "modern_pop": ("#f7eee0", "#22243a", "#ff5d73", "#ffc857"),
    "prehistoric_cave": ("#38231c", "#f2c078", "#d46a3b", "#f4dfb2"),
    "cozy_storytelling": ("#f4ead7", "#344f4d", "#d88c58", "#fff7e8"),
    "historical_cartoon": ("#e8d5ad", "#352c29", "#9b563b", "#f8edcf"),
    "minimal_line_art": ("#f7f7f2", "#252a2d", "#1a9a9a", "#ffffff"),
    "colorful_handdrawn": ("#f4eddf", "#29334a", "#e75c75", "#f5c451"),
    "retro_tv": ("#152b2b", "#e2efd1", "#e6a756", "#f7f6dc"),
    "amber_noir": ("#101820", "#f3c274", "#d9743f", "#d6e3e4"),
    "survival_thriller": ("#18232b", "#e8e6d7", "#e46f4b", "#8bb2b2"),
    "character_explainer": ("#eef3f0", "#283c49", "#26a7a1", "#f4b942"),
    # OpenMontage playbooks are first-class visual styles, not labels.
    "clean-professional": ("#ffffff", "#1f2937", "#2563eb", "#f59e0b"),
    "flat-motion-graphics": ("#0f172a", "#f8fafc", "#7c3aed", "#ec4899"),
    "minimalist-diagram": ("#fafafa", "#1a1a2e", "#e94560", "#0f3460"),
    "anime-ghibli": ("#0a0a1a", "#f0e6d3", "#ffb347", "#2d5016"),
}

PROCEDURAL_STYLES = {
    "cut_paper": ("#f2e8d5", "#26324a", "#ef715d", "#e9bd4f"),
    "crosshatch": ("#eee7d9", "#26313d", "#bb6047", "#477c78"),
    "riso": ("#f5e8d5", "#243c72", "#e45562", "#f1bf45"),
    "sketchbook": ("#faf7ec", "#30383d", "#4b8b82", "#dd785c"),
    "math": ("#edf3f3", "#183e55", "#e07855", "#e8bd4a"),
    "pixel": ("#18202b", "#f2f0d5", "#e4605c", "#5fc2a4"),
    "isometric": ("#e9f0e9", "#263d45", "#e17b52", "#e6bd58"),
    # OpenMontage playbooks used by the Animation pipeline.
    "clean-professional": ("#ffffff", "#1f2937", "#2563eb", "#f59e0b"),
    "flat-motion-graphics": ("#0f172a", "#f8fafc", "#7c3aed", "#ec4899"),
    "minimalist-diagram": ("#fafafa", "#1a1a2e", "#e94560", "#0f3460"),
    "anime-ghibli": ("#0a0a1a", "#f0e6d3", "#ffb347", "#2d5016"),
}


def default_storyboard(brief: str, duration_s: int, language: str = "vi") -> list[dict]:
    """Create a small deterministic storyboard; no model/API call is made."""
    clean = " ".join((brief or "").split())
    chunks = [part.strip(" ,.;:") for part in clean.replace("?", ".").replace("!", ".").split(".") if part.strip(" ,.;:")]
    title = chunks[0] if chunks else ("Một ý tưởng mới" if language == "vi" else "A new idea")
    labels = [title, "Bắt đầu từ điều quan trọng", "Thử một bước nhỏ", "Kết quả đến từ sự đều đặn"] if language == "vi" else [title, "Start with what matters", "Try one small step", "Consistency creates progress"]
    settings = ["Không gian mở đầu", "Bàn làm việc sáng", "Con đường phía trước", "Khoảnh khắc hoàn thành"]
    actions = ["Nhân vật giới thiệu chủ đề", "Nhân vật sắp xếp các lựa chọn", "Nhân vật thử hành động mới", "Nhân vật chia sẻ kết quả"]
    count = max(1, min(4, int(duration_s / 3) or 1))
    each = max(float(duration_s) / count, 1.0)
    return [{
        "setting": settings[i], "subject": "Nhân vật minh hoạ",
        "action": actions[i], "props": ["thẻ ý tưởng", "đèn nhỏ"],
        "movement": ["đi vào khung hình và vẫy tay", "chỉ vào thẻ rồi gật đầu", "bước tới và nâng biểu tượng", "đưa tay chào, nền chuyển sáng"][i],
        "dialogue": (chunks[i] if i < len(chunks) else labels[i])[:70], "duration": each,
    } for i in range(count)]


def resolve_playbook_style(style: str, playbook: str | None, kind: str = "stickman") -> str:
    """Resolve the selected OpenMontage playbook into the actual canvas theme.

    The playbook remains the user-facing source of truth. The returned key is
    only the renderer implementation key and is deliberately shared by both
    procedural and stickman canvases so a selected playbook cannot silently
    fall back to a default engine preset.
    """
    selected = str(playbook or "").strip()
    if selected in {"clean-professional", "flat-motion-graphics", "minimalist-diagram", "anime-ghibli"}:
        return selected
    return str(style or ("classic_bw" if kind == "stickman" else "cut_paper"))


def canvas_html(brief: str, scenes: list[dict], style: str, duration_s: int, kind: str = "stickman") -> str:
    """Build a deterministic Canvas animation with visibly distinct style art direction."""
    if kind == "stickman" and style == "modern_pop":
        return _modern_pop_canvas_html(brief, scenes, duration_s)
    if kind == "stickman" and style == "prehistoric_cave":
        return _prehistoric_cave_canvas_html(brief, scenes, duration_s)
    palettes = STICKMAN_STYLES if kind == "stickman" else PROCEDURAL_STYLES
    bg, ink, accent, secondary = palettes.get(style, next(iter(palettes.values())))
    scene_data = []
    for scene in scenes:
        scene_data.append({
            "title": str(scene.get("dialogue") or scene.get("text") or scene.get("action") or brief)[:90],
            "setting": str(scene.get("setting") or "Không gian mở đầu")[:80],
            "subject": str(scene.get("subject") or "Nhân vật minh hoạ")[:80],
            "action": str(scene.get("action") or scene.get("movement") or "Chuyển động nhẹ")[:100],
            "movement": str(scene.get("movement") or "")[:100],
            "props": [str(item)[:48] for item in (scene.get("props") or [])[:4]],
        })
    js_data = json.dumps(scene_data or [{"title": brief[:90], "setting": "Không gian mở đầu", "action": "Chuyển động nhẹ"}], ensure_ascii=False).replace("</", "<\\/")
    is_stickman = kind == "stickman"
    template = r'''<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Video Director</title>
<style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;background:__BG__}canvas{display:block;width:100vw;height:100vh}</style></head><body>
<canvas id="canvas" width="1280" height="720"></canvas><script>
const c=document.getElementById('canvas'),x=c.getContext('2d'),S=__SCENES__,P=__PALETTE__,STYLE='__STYLE__',STICK=__STICK__,DURATION=__DURATION__,TAU=Math.PI*2;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v)), wave=(t,f=1)=>Math.sin(t*TAU*f), ink=P.ink,accent=P.accent,secondary=P.secondary,bg=P.bg;
function line(a,b,d,e,color=ink,w=8){x.strokeStyle=color;x.lineWidth=w;x.lineCap='round';x.lineJoin='round';x.beginPath();x.moveTo(a,b);x.lineTo(d,e);x.stroke()}
function circle(a,b,r,color){x.fillStyle=color;x.beginPath();x.arc(a,b,r,0,TAU);x.fill()}
function rect(a,b,w,h,color){x.fillStyle=color;x.fillRect(a,b,w,h)}
function round(a,b,w,h,r,color){x.fillStyle=color;x.beginPath();x.roundRect(a,b,w,h,r);x.fill()}
function background(t){
 rect(0,0,1280,720,bg);
 if(STYLE==='classic_bw'){rect(70,60,1140,600,'#202127');x.globalAlpha=.14;for(let i=0;i<13;i++)line(100,110+i*44,1180,110+i*44,'#d9d4c8',1);x.globalAlpha=1;}
 else if(STYLE==='prehistoric_cave'){rect(0,0,1280,720,'#38231c');for(let i=0;i<9;i++){x.globalAlpha=.08;circle((i*197+90)%1280,100+(i*83)%510,45+i%4*12,'#f4dfb2')}x.globalAlpha=1;rect(0,580,1280,140,'#251813');}
 else if(STYLE==='cozy_storytelling'){rect(0,0,1280,500,'#f4ead7');rect(0,500,1280,220,'#d8b995');round(115,115,250,230,10,'#fff7e8');rect(138,138,204,184,'#d9edf0');line(240,138,240,322,'#fff7e8',12);line(138,230,342,230,'#fff7e8',12);round(860,350,230,22,8,'#8a5f44');line(900,372,890,530,'#8a5f44',12);line(1050,372,1060,530,'#8a5f44',12);circle(976,318,28,'#e6a756');}
 else if(STYLE==='historical_cartoon'){rect(0,0,1280,720,'#e8d5ad');for(let i=0;i<5;i++)line(0,490+i*44,1280,490+i*44,'#b79a6d',2);rect(890,210,210,280,'#a75c40');for(let i=0;i<3;i++){rect(860-i*18,205-i*48,246+i*36,28,'#49372f');line(860-i*18,205-i*48,983,120-i*48,'#49372f',5);line(1106+i*18,205-i*48,983,120-i*48,'#49372f',5);}rect(964,350,40,140,'#e8d5ad');}
 else if(STYLE==='minimal_line_art'){rect(0,0,1280,720,'#f7f7f2');for(let i=0;i<5;i++)line(0,580+i*22,1280,580+i*22,'#e2e3dc',1);}
 else if(STYLE==='colorful_handdrawn'){rect(0,0,1280,720,'#f4eddf');for(let i=0;i<18;i++){x.globalAlpha=.15;circle((i*173+50)%1280,(i*97+40)%650,18+i%4*8,[accent,secondary,'#74a7a0','#e6a756'][i%4])}x.globalAlpha=1;}
 else if(STYLE==='retro_tv'){rect(0,0,1280,720,'#101a1b');round(68,46,1144,628,54,'#263b37');round(91,70,1098,580,40,'#152b2b');x.save();x.beginPath();x.roundRect(105,84,1070,552,70);x.clip();for(let y=90;y<640;y+=7){x.globalAlpha=.14;rect(105,y,1070,2,'#d7efc9')}x.restore();x.globalAlpha=1;}
 else if(STYLE==='amber_noir'){rect(0,0,1280,720,'#101820');let g=x.createRadialGradient(590,370,20,590,370,500);g.addColorStop(0,'rgba(217,116,63,.38)');g.addColorStop(1,'rgba(0,0,0,.1)');rect(0,0,1280,720,'#101820');x.fillStyle=g;x.fillRect(0,0,1280,720);rect(0,575,1280,145,'#0b1118');}
 else if(STYLE==='survival_thriller'){rect(0,0,1280,720,'#18232b');for(let i=0;i<17;i++){x.globalAlpha=.22;line((i*117+t*.015)%1400-80,50,(i*117+t*.015)%1400-280,650,'#8bb2b2',2)}x.globalAlpha=1;rect(0,575,1280,145,'#111a20');circle(1020,180,90,'#e46f4b');}
 else if(STYLE==='clean-professional'){rect(0,0,1280,720,'#ffffff');rect(0,0,1280,18,accent);round(72,80,1136,520,24,'#f9fafb');x.globalAlpha=.18;for(let i=0;i<7;i++)line(110+i*150,160,110+i*150,560,accent,2);x.globalAlpha=1;}
 else if(STYLE==='flat-motion-graphics'){rect(0,0,1280,720,'#0f172a');round(70,65,1140,590,32,'#1e293b');for(let i=0;i<6;i++){x.globalAlpha=.22;circle(120+i*220,160+(i%2)*180,70,[accent,secondary,'#06b6d4'][i%3])}x.globalAlpha=1;}
 else if(STYLE==='minimalist-diagram'){rect(0,0,1280,720,'#fafafa');for(let i=0;i<7;i++)line(90,130+i*72,1190,130+i*72,'#e5e7eb',2);for(let i=0;i<6;i++)circle(180+i*180,130+(i%3)*144,9,accent);}
 else if(STYLE==='anime-ghibli'){rect(0,0,1280,720,'#0a0a1a');let sky=x.createLinearGradient(0,0,0,720);sky.addColorStop(0,'#1a2332');sky.addColorStop(1,'#0a0a1a');x.fillStyle=sky;x.fillRect(0,0,1280,720);circle(1040,150,82,'#ffb347');for(let i=0;i<9;i++){x.globalAlpha=.28;circle((i*171+80)%1280,180+(i%4)*85,4,'#f0e6d3')}x.globalAlpha=1;rect(0,575,1280,145,'#14251a');}
 else {rect(0,0,1280,720,'#eef3f0');for(let i=0;i<8;i++){line(110+i*145,570,110+i*145,210,'#d4e4df',2);circle(110+i*145,190,7,accent)}}
 if(STYLE==='isometric'){x.globalAlpha=.2;for(let n=-500;n<1500;n+=64){line(n,650,n+360,290,ink,2);line(n,290,n+360,650,ink,2)}x.globalAlpha=1;}
 if(STYLE==='math'){x.globalAlpha=.16;for(let xx=70;xx<1250;xx+=48)line(xx,90,xx,650,ink,1);for(let yy=90;yy<660;yy+=48)line(50,yy,1230,yy,ink,1);x.globalAlpha=1;}
}
function drawSubject(scene,t,progress){
 const action=(scene.action+' '+scene.movement).toLowerCase(),walk=wave(t,1.6),bob=Math.abs(walk)*7;
 const cx=STICK?460+Math.sin(progress*TAU)*72:490+Math.sin(progress*TAU)*35,ground=535-bob,head=STICK?48:65;
 const pose=/vẫy|chào|giơ|nâng|wave|raise/.test(action)?1:/ngồi|nghỉ|sit/.test(action)?2:0;
 const lineColor=STYLE==='classic_bw'?'#f5f1e8':STYLE==='minimal_line_art'?'#252a2d':STYLE==='prehistoric_cave'?'#f2c078':ink;
 if(STICK){
   const faceY=ground-244;
   if(STYLE==='prehistoric_cave'){x.globalAlpha=.22;circle(cx,faceY,head+18,'#d46a3b');x.globalAlpha=1;}
   if(STYLE==='historical_cartoon'){rect(cx-38,ground-178,76,112,'#9b563b');round(cx-43,faceY-75,86,32,12,'#49372f');}
   if(STYLE==='colorful_handdrawn'){x.globalAlpha=.75;circle(cx,faceY,head+9,'#f5c451');x.globalAlpha=1;}
   if(STYLE==='amber_noir'||STYLE==='survival_thriller'){let glow=x.createRadialGradient(cx,faceY,10,cx,faceY,260);glow.addColorStop(0,'rgba(243,194,116,.5)');glow.addColorStop(1,'rgba(16,24,32,0)');x.fillStyle=glow;x.fillRect(cx-270,faceY-270,540,540);}
   circle(cx,faceY,head,STYLE==='retro_tv'?'#e2efd1':STYLE==='prehistoric_cave'?'#f2c078':'#fff7e8');x.strokeStyle=lineColor;x.lineWidth=STYLE==='minimal_line_art'?4:8;x.beginPath();x.arc(cx,faceY,head,0,TAU);x.stroke();
   if(STYLE==='cozy_storytelling'){circle(cx,faceY,head-9,'#f0c8a5');circle(cx-17,faceY-5,4,lineColor);circle(cx+17,faceY-5,4,lineColor);}
   if(STYLE==='historical_cartoon'){circle(cx,faceY-head+4,head+5,'#352c29');rect(cx-head-5,faceY-head,head*2+10,20,'#9b563b');}
   circle(cx-14,faceY-5,4,lineColor);circle(cx+14,faceY-5,4,lineColor);line(cx-10,faceY+17,cx+10,faceY+17,lineColor,3);
   line(cx,faceY+head,cx,ground-58,lineColor,STYLE==='minimal_line_art'?6:11);
   line(cx,ground-160,cx-64,ground-111+walk*18,lineColor,9);line(cx,ground-160,pose===1?cx+75:cx+64,pose===1?ground-225+walk*14:ground-111-walk*18,lineColor,9);
   line(cx,ground-58,cx-44+walk*22,ground,lineColor,10);line(cx,ground-58,cx+44-walk*22,ground,lineColor,10);
   if(STYLE==='modern_pop'){round(cx-38,faceY-head-16,76,22,9,'#ef4854');round(cx-31,faceY-head-42,62,31,15,'#ef4854');rect(cx-27,faceY+head+3,54,75,'#ffd84e');}
   else if(STYLE==='retro_tv'){round(cx-45,faceY-head-18,90,16,8,'#e6a756');}
   else if(STYLE==='character_explainer'){rect(cx-29,faceY+head+2,58,77,'#26a7a1');circle(cx+120,ground-180,40,'#f4b942');line(cx+120,ground-140,cx+120,ground-92,'#283c49',6);line(cx+120,ground-125,cx+92,ground-104,'#283c49',5);line(cx+120,ground-125,cx+148,ground-104,'#283c49',5);}
   if(STYLE==='survival_thriller'){line(cx-55,ground-186,cx-80,ground-162,'#e46f4b',6);line(cx+55,ground-186,cx+80,ground-162,'#e46f4b',6);}
 }else{
   x.save();x.translate(cx,ground-100);x.rotate(Math.sin(t*TAU)*.045);
   if(STYLE==='pixel'){for(let yy=-70;yy<=70;yy+=22)for(let xx=-70;xx<=70;xx+=22)if(Math.abs(xx)+Math.abs(yy)<112)rect(xx,yy,22,22,[accent,secondary,bg][((xx+yy+210)/22|0)%3]);}
   else if(STYLE==='isometric'){x.beginPath();x.moveTo(0,-95);x.lineTo(76,-50);x.lineTo(76,45);x.lineTo(0,90);x.lineTo(-76,45);x.lineTo(-76,-50);x.closePath();x.fillStyle=accent;x.fill();line(0,-95,0,0,ink,4);line(-76,-50,0,0,ink,4);line(76,-50,0,0,ink,4);}
   else {circle(0,0,90,secondary);round(-64,-75,128,150,STYLE==='cut_paper'?4:28,accent);circle(0,-12,32,bg);if(STYLE==='cut_paper'){x.globalAlpha=.25;circle(-20,-25,85,'#fff');x.globalAlpha=1;}if(STYLE==='riso'){x.globalAlpha=.45;circle(22,12,74,'#e45562');x.globalAlpha=1;}if(STYLE==='crosshatch'||STYLE==='sketchbook'){x.save();x.beginPath();x.rect(-63,-74,126,148);x.clip();x.globalAlpha=.35;for(let n=-120;n<130;n+=13){line(n,-80,n+110,90,ink,2);if(STYLE==='crosshatch')line(n+30,-80,n-80,90,ink,1)}x.restore();x.globalAlpha=1;}}
   x.restore();
 }
 // Draw up to four scene props as distinct semantic pictograms rather than a repeated placeholder.
 (scene.props||[]).slice(0,3).forEach((prop,i)=>{const px=790+i*116,py=395+(i%2)*48,word=prop.toLowerCase();
   if(/sách|book|thẻ|card|giấy|paper/.test(word)){round(px-34,py-38,68,78,5,STYLE==='prehistoric_cave'?'#f4dfb2':'#fff7e8');line(px-21,py-15,px+20,py-15,accent,4);line(px-21,py,px+14,py,ink,3);}
   else if(/đèn|light|lamp/.test(word)){line(px,py-35,px,py-3,ink,5);round(px-28,py-8,56,18,7,accent);circle(px,py+15,20,secondary);}
   else if(/điện thoại|phone|app/.test(word)){round(px-25,py-43,50,86,9,ink);round(px-20,py-35,40,66,5,'#fff');circle(px,py+37,3,accent);}
   else if(/cây|tree|hoa|flower/.test(word)){line(px,py+38,px,py-5,ink,6);circle(px,py-22,25,accent);circle(px-18,py-5,13,secondary);circle(px+18,py-5,13,secondary);}
   else {circle(px,py,28,[accent,secondary,'#e6a756'][i%3]);if(STYLE==='prehistoric_cave'){line(px-16,py,px+16,py,'#38231c',4);}}
 });
}
function texture(t){
 if(STYLE==='retro_tv'){x.globalAlpha=.12;for(let y=88;y<638;y+=5)rect(105,y,1070,1,'#e2efd1');x.globalAlpha=1;}
 if(STYLE==='colorful_handdrawn'||STYLE==='sketchbook'){x.globalAlpha=.14;for(let i=0;i<28;i++){const px=(i*193+47)%1260,py=(i*113+31)%680;line(px,py,px+18+Math.sin(i)*8,py-10,ink,1.5)}x.globalAlpha=1;}
 if(STYLE==='riso'){x.globalAlpha=.12;for(let i=0;i<18;i++)circle((i*177+20)%1280,(i*91+36)%700,24,accent);x.globalAlpha=1;}
 if(STYLE==='prehistoric_cave'){x.globalAlpha=.75;for(let i=0;i<7;i++){const px=130+i*170,py=160+(i%3)*46;line(px,py+28,px+10,py-18,secondary,5);line(px+10,py-18,px+28,py+10,secondary,4)}x.globalAlpha=1;}
}
function draw(ms){const t=ms/1000,progress=(t/DURATION)%1,scenePos=progress*S.length,index=Math.min(S.length-1,Math.floor(scenePos)),scene=S[index];background(ms);drawSubject(scene,t,progress);texture(ms);
 if(STYLE==='classic_bw'||STYLE==='amber_noir'||STYLE==='survival_thriller'){x.globalAlpha=.55;rect(0,0,1280,35,'#080a0d');rect(0,685,1280,35,'#080a0d');x.globalAlpha=1;}
 const title=scene.title||'';x.textAlign='center';x.font=STYLE==='historical_cartoon'?'700 34px Georgia,serif':'700 30px system-ui,sans-serif';x.fillStyle=STYLE==='amber_noir'?'#f3c274':STYLE==='retro_tv'?'#e2efd1':ink;let caption=title;while(x.measureText(caption).width>900&&caption.length>8)caption=caption.slice(0,-2);x.fillText(caption,640,638);
 if(STYLE==='retro_tv'){x.strokeStyle='#e6a756';x.lineWidth=3;x.beginPath();x.roundRect(91,70,1098,580,42);x.stroke();}
 if(STYLE==='survival_thriller'){x.globalAlpha=.15;for(let y=0;y<720;y+=7)rect(0,y,1280,1,'#d9e3df');x.globalAlpha=1;}
 requestAnimationFrame(draw)}requestAnimationFrame(draw);
</script></body></html>'''
    replacements = {
        "__BG__": bg, "__SCENES__": js_data,
        "__PALETTE__": json.dumps({"bg": bg, "ink": ink, "accent": accent, "secondary": secondary}),
        "__STYLE__": style, "__STICK__": str(is_stickman).lower(), "__DURATION__": str(max(1, int(duration_s))),
    }
    for token, value in replacements.items():
        template = template.replace(token, value)
    return template



def image_sequence_html(scenes: list[dict], image_data_urls: list[str], duration_s: int) -> str:
    """Animate generated full-scene artwork with gentle, scene-bound camera motion."""
    if not scenes or len(scenes) != len(image_data_urls):
        raise RuntimeError("Số ảnh minh họa không khớp với số cảnh storyboard.")
    records = []
    for index, (scene, image_url) in enumerate(zip(scenes, image_data_urls)):
        records.append({
            "image": image_url,
            "duration": max(0.1, float(scene.get("duration", 1) or 1)),
            "movement": str(scene.get("movement") or scene.get("action") or "gentle camera move")[:160],
            "seed": index,
        })
    serialized = json.dumps(records, ensure_ascii=False).replace("</", "<\\/")
    return f'''<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI illustrated scenes</title><style>*{{box-sizing:border-box}}html,body{{margin:0;width:100%;height:100%;overflow:hidden;background:#151515}}canvas{{display:block;width:100vw;height:100vh}}</style></head>
<body><canvas id="canvas" width="1280" height="720"></canvas><script>
const c=document.getElementById('canvas'),x=c.getContext('2d'),S={serialized},D={max(1, int(duration_s))},TAU=Math.PI*2;
const images=S.map(scene=>{{const image=new Image();image.src=scene.image;return image}});
let ready=false;Promise.all(images.map(image=>new Promise((resolve,reject)=>{{
 if(image.complete&&image.naturalWidth)resolve();else{{image.onload=resolve;image.onerror=()=>reject(new Error('Ảnh minh họa không tải được'))}}
}}))).then(()=>{{ready=true;window.__videoDirectorReady=true;requestAnimationFrame(draw)}}).catch(error=>{{window.__videoDirectorError=error.message;window.__videoDirectorReady=true}});
const lengths=S.map(scene=>scene.duration),total=lengths.reduce((a,b)=>a+b,0),cumulative=[];let sum=0;for(const length of lengths){{sum+=length;cumulative.push(sum)}}
function cover(image,scale,xShift,yShift){{
 const scaleToCover=Math.max(c.width/image.width,c.height/image.height)*scale,w=image.width*scaleToCover,h=image.height*scaleToCover;
 const maxX=Math.max(0,w-c.width),maxY=Math.max(0,h-c.height),dx=(c.width-w)/2+maxX*xShift,dy=(c.height-h)/2+maxY*yShift;
 x.drawImage(image,dx,dy,w,h);
}}
function camera(scene,index,local){{
 const words=(scene.movement||'').toLowerCase();
 const direction=/trái|left/.test(words)?-1:/phải|right/.test(words)?1:(index%2?1:-1);
 const vertical=/lên|up/.test(words)?-1:/xuống|down/.test(words)?1:0;
 const zoom=/zoom|tiến gần|approach/.test(words)?1.035+local*.055:1.015+local*.045;
 return {{zoom,x:direction*(local-.5)*.045,y:vertical*(local-.5)*.035}};
}}
function draw(ms){{if(!ready)return;const t=(ms/1000)%D,position=(t/D)*total;let index=cumulative.findIndex(end=>position<end);if(index<0)index=S.length-1;
 const start=index?cumulative[index-1]:0,local=Math.max(0,Math.min(1,(position-start)/lengths[index])),scene=S[index],move=camera(scene,index,local);
 x.clearRect(0,0,c.width,c.height);
 // Dissolve between full scene illustrations, with a slow camera move per shot.
 const transition=.18;if(index>0&&local<transition){{cover(images[index-1],1.045,-.015,.01);x.save();x.globalAlpha=local/transition;cover(images[index],move.zoom,move.x,move.y);x.restore()}}
 else cover(images[index],move.zoom,move.x,move.y);
 requestAnimationFrame(draw)}}
</script></body></html>'''


def layered_image_sequence_html(
    scenes: list[dict], backgrounds: list[str], foregrounds: list[str], duration_s: int,
) -> str:
    """Composite scene backgrounds with independently animated character/prop layers."""
    if not scenes or len(scenes) != len(backgrounds) or len(scenes) != len(foregrounds):
        raise RuntimeError("Số lớp ảnh nền/nhân vật không khớp storyboard.")
    records = [{
        "background": bg,
        "foreground": fg,
        "duration": max(0.1, float(scene.get("duration", 1) or 1)),
        "movement": str(scene.get("movement") or scene.get("action") or "gentle movement")[:160],
        "action": str(scene.get("action") or "")[:160],
    } for scene, bg, fg in zip(scenes, backgrounds, foregrounds)]
    data = json.dumps(records, ensure_ascii=False).replace("</", "<\\/")
    return f'''<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Stickman Autopilot layered scenes</title><style>*{{box-sizing:border-box}}html,body{{margin:0;width:100%;height:100%;overflow:hidden;background:#111}}canvas{{display:block;width:100vw;height:100vh}}</style></head>
<body><canvas id="canvas" width="1280" height="720"></canvas><script>
const c=document.getElementById('canvas'),x=c.getContext('2d'),S={data},D={max(1,int(duration_s))};
const images=S.map(scene=>{{const bg=new Image(),fg=new Image();bg.src=scene.background;fg.src=scene.foreground;return{{bg,fg}}}});
const lengths=S.map(scene=>scene.duration),total=lengths.reduce((a,b)=>a+b,0),cumulative=[];let sum=0;for(const length of lengths){{sum+=length;cumulative.push(sum)}}
let ready=false;Promise.all(images.flatMap(pair=>[pair.bg,pair.fg]).map(image=>new Promise((resolve,reject)=>{{
 if(image.complete&&image.naturalWidth)resolve();else{{image.onload=resolve;image.onerror=()=>reject(new Error('Không tải được lớp ảnh của cảnh'))}}
}}))).then(()=>{{ready=true;window.__videoDirectorReady=true;requestAnimationFrame(draw)}}).catch(error=>{{window.__videoDirectorError=error.message;window.__videoDirectorReady=true}});
function cover(image,zoom,panX,panY){{const fit=Math.max(c.width/image.width,c.height/image.height)*zoom,w=image.width*fit,h=image.height*fit;x.drawImage(image,(c.width-w)/2+(w-c.width)*panX,(c.height-h)/2+(h-c.height)*panY,w,h)}}
function contain(image,baseX,baseY,maxW,maxH,dx,dy,turn,scaleY){{const fit=Math.min(maxW/image.width,maxH/image.height),w=image.width*fit,h=image.height*fit;x.save();x.translate(baseX+dx,baseY+dy);x.rotate(turn);x.scale(1,scaleY);x.drawImage(image,-w/2,-h/2,w,h);x.restore()}}
function paint(index,local,alpha){{const pair=images[index],scene=S[index],words=((scene.movement||'')+' '+(scene.action||'')).toLowerCase(),time=performance.now()/1000;
 x.save();x.globalAlpha=alpha;cover(pair.bg,1.025+local*.035,(index%2?1:-1)*(local-.5)*.025,0);
 // Keep the character and its carried/action prop on a separate transparent
 // layer, so movement changes the picture itself instead of only moving camera.
 let dx=0,dy=0,turn=0,scaleY=1;
 if(/walk|run|step|đi|bước|chạy|tiến/.test(words))dx=(local-.5)*70;
 if(/jump|nhảy|hop|bật/.test(words))dy=-48*Math.sin(Math.PI*local);
 if(/pick|lift|raise|nâng|nhặt|đưa|vung/.test(words))turn=Math.sin(local*Math.PI*2)*.035;
 if(/wave|gật|chào|react|giật|bật/.test(words))scaleY=1+.025*Math.sin(time*7);
 dy+=Math.sin(time*3.2+index)*3;
 contain(pair.fg,c.width*.5,c.height*.58,c.width*.42,c.height*.76,dx,dy,turn,scaleY);x.restore();
}}
function draw(ms){{if(!ready)return;const t=(ms/1000)%D,pos=(t/D)*total;let i=cumulative.findIndex(end=>pos<end);if(i<0)i=S.length-1;
 const start=i?cumulative[i-1]:0,local=Math.max(0,Math.min(1,(pos-start)/lengths[i]));x.clearRect(0,0,c.width,c.height);
 const fade=.16;if(i>0&&local<fade){{paint(i-1,1,1);paint(i,local/fade,local/fade)}}else paint(i,local,1);
 requestAnimationFrame(draw)}}
window.__videoDirectorReady=false;requestAnimationFrame(draw);
</script></body></html>'''


def _prehistoric_cave_canvas_html(brief: str, scenes: list[dict], duration_s: int) -> str:
    """A3 Prehistoric Cave: rough, earthy cave scenes with expressive cavemen.

    This follows the upstream style direction (rough hand-drawn lines, earthy
    settings, big reactions, character interaction and comic pauses) with a
    deterministic Canvas renderer. It intentionally avoids the generic UI
    title cards, modern props and clean line-stickman used by the fallback.
    """
    scene_data = [{
        "setting": str(scene.get("setting") or "Inside a prehistoric cave")[:100],
        "subject": str(scene.get("subject") or "two cavemen")[:100],
        "action": str(scene.get("action") or scene.get("movement") or "react to a surprising discovery")[:150],
        "props": [str(item)[:50] for item in (scene.get("props") or [])[:5]],
    } for scene in scenes]
    if not scene_data:
        scene_data = [{"setting": brief[:100], "subject": "two cavemen", "action": "react to a surprising discovery", "props": []}]
    serialized = json.dumps(scene_data, ensure_ascii=False).replace("</", "<\\/")
    html = r'''<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Prehistoric Cave</title><style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#38231c}canvas{display:block;width:100vw;height:100vh}</style></head>
<body><canvas id="canvas" width="1280" height="720"></canvas><script>
const c=document.getElementById('canvas'),x=c.getContext('2d'),S=__SCENES__,D=__DURATION__,TAU=Math.PI*2;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
function path(points,fill,stroke='#2d1c17',width=8){x.beginPath();x.moveTo(points[0][0],points[0][1]);for(let i=1;i<points.length;i++)x.lineTo(points[i][0],points[i][1]);x.closePath();x.fillStyle=fill;x.fill();x.strokeStyle=stroke;x.lineWidth=width;x.lineJoin='round';x.lineCap='round';x.stroke()}
function line(a,b,d,e,color='#2d1c17',w=8){x.strokeStyle=color;x.lineWidth=w;x.lineCap='round';x.lineJoin='round';x.beginPath();x.moveTo(a,b);x.lineTo(d,e);x.stroke()}
function ellipse(a,b,rx,ry,color,stroke='#2d1c17',w=6,rot=0){x.beginPath();x.ellipse(a,b,rx,ry,rot,0,TAU);x.fillStyle=color;x.fill();x.strokeStyle=stroke;x.lineWidth=w;x.stroke()}
function circle(a,b,r,color,stroke='#2d1c17',w=6){x.beginPath();x.arc(a,b,r,0,TAU);x.fillStyle=color;x.fill();x.strokeStyle=stroke;x.lineWidth=w;x.stroke()}
function roughStroke(seed,baseY,color){let q=seed|0;const rand=()=>{q=(q*1664525+1013904223)>>>0;return q/4294967296};x.strokeStyle=color;x.lineWidth=2.4;x.globalAlpha=.28;for(let i=0;i<27;i++){const px=rand()*1280,py=baseY+rand()*170;x.beginPath();x.moveTo(px,py);x.lineTo(px+(rand()-.5)*45,py+(rand()-.5)*18);x.stroke()}x.globalAlpha=1}
function cave(t,idx){
 const g=x.createLinearGradient(0,0,0,720);g.addColorStop(0,'#543327');g.addColorStop(.55,'#795039');g.addColorStop(1,'#b87945');x.fillStyle=g;x.fillRect(0,0,1280,720);
 // Broken cave ceiling and side walls frame an open story stage.
 path([[0,0],[1280,0],[1280,110],[1190,145],[1110,108],[1032,155],[955,119],[870,172],[770,125],[690,174],[596,126],[510,163],[420,112],[335,164],[245,119],[165,158],[80,115],[0,155]],'#34221d','#291b17',5);
 path([[0,145],[115,125],[160,240],[110,328],[156,440],[95,552],[0,574]],'#513329','#35231c',7);
 path([[1280,142],[1180,120],[1145,246],[1190,333],[1138,450],[1200,564],[1280,585]],'#513329','#35231c',7);
 // Mottled pigment and rough scratch marks provide the hand-painted surface.
 roughStroke(9182+idx*117,185,'#e0a566');roughStroke(1743+idx*89,390,'#321f1a');
 for(let i=0;i<9;i++){const px=190+i*116,py=210+Math.sin(i*2.3+idx)*26;ellipse(px,py,32+(i%3)*8,18+(i%2)*7,'rgba(224,165,102,.12)','rgba(42,27,22,.25)',3,i*.12)}
 // Ochre handprint and simple animal glyphs, like cave-wall pigment.
 x.save();x.translate(975,265);x.rotate(-.18);x.globalAlpha=.55;x.fillStyle='#d7854e';x.beginPath();x.ellipse(0,22,23,31,0,0,TAU);x.fill();for(let i=0;i<4;i++){x.beginPath();x.ellipse(-18+i*12,-12-(i%2)*6,5,19,-.1,0,TAU);x.fill()}x.restore();x.globalAlpha=1;
 line(260,284,293,258,'#2d1c17',5);line(293,258,329,273,'#2d1c17',5);line(329,273,356,255,'#2d1c17',5);line(275,295,345,295,'#2d1c17',5);
 // Ground is irregular stone and ash, not a flat modern floor/grid.
 path([[0,572],[117,549],[230,568],[350,550],[475,574],[595,554],[725,576],[850,550],[980,572],[1100,550],[1280,576],[1280,720],[0,720]],'#4a2e24','#2b1d18',7);
 for(let i=0;i<12;i++){let px=48+i*109;line(px,632+(i%3)*19,px+48,626+(i%4)*18,'#9c6541',3)}
 // Campfire flicker anchors the scene and illuminates the rough cave.
 const flick=Math.sin(t*13+idx)*11;ellipse(635,590,78,22,'#2a1c18','#2a1c18',1);
 path([[602,579],[626,539],[640,563],[662,526],[678,577]],'#e06b32','#7a3a22',5);
 path([[622,574],[637,548+flick*.25],[650,571]],'#ffd17a','#b75a2d',4);
 line(578,601,689,583,'#35231d',12);line(590,583,680,608,'#35231d',10);
}
function caveman(cx,ground,t,variant,pose){
 const phase=t*5+variant*1.7,bob=Math.sin(phase)*3,skin=variant?'#d99057':'#e4a464',hide=variant?'#5d382b':'#70432c';x.save();x.translate(cx,bob);
 // Legs with hide wraps and rough feet.
 line(-11,ground-86,-25+Math.sin(phase)*8,ground-19,'#33221c',13);line(15,ground-86,34-Math.sin(phase)*8,ground-20,'#33221c',13);
 line(-25+Math.sin(phase)*8,ground-19,-47,ground-12,'#33221c',11);line(34-Math.sin(phase)*8,ground-20,55,ground-16,'#33221c',11);
 path([[-35,ground-100],[-28,ground-168],[-12,ground-190],[18,ground-180],[37,ground-133],[31,ground-91],[3,ground-82]],hide,'#33221c',8);
 // Roughly spotted animal-hide patches and belt.
 ellipse(-10,ground-145,11,7,'#d59a60','#4b3025',3,-.4);ellipse(17,ground-122,8,6,'#d59a60','#4b3025',3,.3);line(-31,ground-106,31,ground-108,'#d8a366',7);
 // Arms use broad bent strokes; the acting arm changes by shot.
 const lift=pose==='offer'?-36:pose==='point'?-12:pose==='surprise'?-54:8;
 line(-18,ground-164,-54,ground-124,'#33221c',14);line(-54,ground-124,-66,ground-88,'#33221c',12);
 line(20,ground-164,48,ground-139,'#33221c',14);line(48,ground-139,67,ground+lift,'#33221c',12);
 circle(68,ground+lift,7,skin,'#33221c',4);
 // Big head, messy hair, heavy brows and expressive face.
 circle(0,ground-218,43,skin,'#33221c',8);
 for(let i=0;i<9;i++){let a=Math.PI*1.08+i*.115;line(Math.cos(a)*37,ground-218+Math.sin(a)*37,Math.cos(a)*56,ground-218+Math.sin(a)*56-5,'#33221c',7)}
 ellipse(-14,ground-222,7,9,'#fff','#33221c',3);ellipse(12,ground-222,7,9,'#fff','#33221c',3);
 line(-23,ground-237,-7,ground-232,'#33221c',7);line(5,ground-233,23,ground-238,'#33221c',7);
 if(pose==='surprise'){x.beginPath();x.ellipse(0,ground-202,8,12,0,0,TAU);x.fillStyle='#51271f';x.fill();x.fill()}else{line(-8,ground-198,9,ground-198,'#713c2b',5)}
 // A rough animal-skin shoulder strap keeps the silhouette distinct from a stick figure.
 line(-18,ground-178,22,ground-111,'#d9a064',6);x.restore();
}
function drawProp(scene,idx,t){const words=[scene.action,...scene.props].join(' ').toLowerCase();
 if(/(?:tend|light|stoke|feed|đốt|nhóm|châm).{0,30}(?:fire|lửa)|(?:fire|lửa).{0,30}(?:tend|light|stoke|đốt|nhóm)/.test(words))return;
 if(/thịt|meat|steak|xương|bone|mammoth|voi|đồ ăn|food/.test(words)){
   const bob=Math.sin(t*5)*3;line(607,510+bob,682,477+bob,'#5b3928',12);line(671,483+bob,696,463+bob,'#ead2a4',9);ellipse(664,481+bob,23,15,'#9b4b32','#35231c',5,-.5);circle(687,466+bob,8,'#d19a62','#35231c',4);
 }else if(/hoa|flower|cây|plant|nụ/.test(words)){
   const sway=Math.sin(t*3)*5;line(650,531,650+sway,457,'#514a2c',8);for(let i=0;i<5;i++){let a=i*TAU/5;circle(650+sway+Math.cos(a)*16,445+Math.sin(a)*16,10,'#d27a48','#39241d',4)}circle(650+sway,445,7,'#efc26f','#39241d',3);
 }else if(/vẽ|draw|painting|hang|cave art|hình/.test(words)){
   line(612,310,674,270,'#2e201b',10);line(674,270,695,278,'#d8a567',8);line(684,276,703,286,'#d8a567',4);
 }else{
   // A primitive spear and chipped-stone point read as cave tools.
   line(650,523,715,414,'#593823',10);path([[715,414],[744,390],[732,425]],'#d6c298','#38261d',4);
 }
}
function draw(ms){const seconds=(ms/1000)%D,whole=seconds/D*S.length,index=Math.min(S.length-1,Math.floor(whole)),u=whole-index,scene=S[index];
 x.clearRect(0,0,1280,720);cave(seconds,index);
 // Story beats switch from a two-person wide shot to a reaction close-up.
 const close=/surpris|discover|shock|realiz|react|gasp/i.test(scene.action||'');
 const drift=(u<.14?0:(u<.66?(u-.14)/.52:1))*22;
 x.save();if(close){x.translate(-30,0);x.scale(1.07,1.07)}
 const offering=/offer|give|show|present|hand|đưa|tặng|trao/i.test(scene.action||'');
 const left=close?450:(offering?500:470-drift),right=close?760:(offering?760:790+drift);
 const p=offering?'offer':(/point|draw|explain|chỉ|vẽ/i.test(scene.action||'')?'point':(close?'surprise':'talk'));
 caveman(left,568,seconds,0,p);caveman(right,570,seconds,1,close?'surprise':'talk');drawProp(scene,index,seconds);x.restore();
 // Brief comic reaction pause: body motion settles near the scene's end.
 const pause=u>.78?Math.max(0,(u-.78)/.22):0;x.globalAlpha=pause*.85;x.fillStyle='#f0bb72';x.beginPath();x.arc(0,0,12+pause*9,0,TAU);x.fill();x.globalAlpha=1;
 requestAnimationFrame(draw)}requestAnimationFrame(draw);
'''.replace("__SCENES__", serialized).replace("__DURATION__", str(max(1, int(duration_s)))) + r'''</script></body></html>'''
    return html
def _modern_pop_canvas_html(brief: str, scenes: list[dict], duration_s: int) -> str:
    """A2 Modern Pop: consistent red-beanie/yellow-shirt hero in a bright tech studio.

    This is a deterministic renderer, not an LLM-authored canvas. Scene text is
    used only to choose simple visual props and poses; it is never drawn as UI.
    Dialogue remains available to the existing TTS/subtitle post-processing.
    """
    scene_data = [{
        "setting": str(scene.get("setting") or "A bright modern studio")[:100],
        "subject": str(scene.get("subject") or "the main character")[:100],
        "action": str(scene.get("action") or scene.get("movement") or "looks toward the idea")[:140],
        "props": [str(item)[:50] for item in (scene.get("props") or [])[:4]],
    } for scene in scenes]
    if not scene_data:
        scene_data = [{"setting": brief[:100], "subject": "the main character", "action": "explores a new idea", "props": []}]
    serialized = json.dumps(scene_data, ensure_ascii=False).replace("</", "<\\/")
    html = r'''<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Modern Pop</title>
<style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#fff}canvas{display:block;width:100vw;height:100vh}</style></head>
<body><canvas id="canvas" width="1280" height="720"></canvas><script>
const c=document.getElementById('canvas'),x=c.getContext('2d');
const S=__SCENES__,D=__DURATION__,TAU=Math.PI*2;
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
function line(a,b,d,e,color='#202b3c',w=8){x.strokeStyle=color;x.lineWidth=w;x.lineCap='round';x.lineJoin='round';x.beginPath();x.moveTo(a,b);x.lineTo(d,e);x.stroke()}
function circle(a,b,r,color){x.fillStyle=color;x.beginPath();x.arc(a,b,r,0,TAU);x.fill()}
function round(a,b,w,h,r,color){x.fillStyle=color;x.beginPath();x.roundRect(a,b,w,h,r);x.fill()}
function drawGrid(){
  const horizon=468;
  x.fillStyle='#fff';x.fillRect(0,0,1280,720);
  const glow=x.createRadialGradient(640,370,40,640,370,650);glow.addColorStop(0,'rgba(56,206,232,.075)');glow.addColorStop(1,'rgba(255,255,255,0)');x.fillStyle=glow;x.fillRect(0,0,1280,720);
  x.fillStyle='#f8fbfc';x.fillRect(0,horizon,1280,252);line(0,horizon,1280,horizon,'#dce8ed',2);
  x.strokeStyle='rgba(78,119,139,.12)';x.lineWidth=1;
  for(let i=-10;i<=10;i++){x.beginPath();x.moveTo(640+i*15,horizon);x.lineTo(640+i*105,720);x.stroke()}
  for(let k=1;k<=7;k++){const y=horizon+Math.pow(k/7,1.7)*252;x.beginPath();x.moveTo(0,y);x.lineTo(1280,y);x.stroke()}
  // Quiet floating glass shapes, the A2.1 reference's cyan tech accents.
  round(900,150,208,120,18,'rgba(234,250,253,.52)');x.strokeStyle='rgba(63,195,220,.34)';x.lineWidth=2;x.stroke();
  round(927,177,112,8,4,'rgba(49,186,214,.42)');round(927,197,150,6,3,'rgba(93,174,195,.18)');round(927,215,126,6,3,'rgba(93,174,195,.16)');
  circle(988,292,5,'rgba(46,197,222,.4)');circle(1010,292,5,'rgba(46,197,222,.24)');circle(1032,292,5,'rgba(46,197,222,.16)');
}
function drawHero(cx,ground,t,pose){
  const walk=Math.sin(t*TAU*2.1), bob=Math.abs(Math.sin(t*TAU*2.1))*5;
  const headY=ground-176-bob, shirtY=ground-118-bob;
  x.save();x.translate(cx,0);
  // Thin dark stick limbs remain separate from the filled yellow shirt.
  const armSwing=pose==='wave'?Math.sin(t*TAU*2)*18:walk*19;
  line(-3,shirtY+12,-33+walk*8,ground-37,'#202b3c',8);
  line(-33+walk*8,ground-37,-43-walk*10,ground-8,'#202b3c',7);
  line(3,shirtY+12,34+armSwing,ground-58,'#202b3c',8);
  circle(34+armSwing,ground-58,5,'#202b3c');
  // Yellow A2 shirt, tapered slightly to keep a drawn character silhouette.
  x.fillStyle='#ffd84e';x.strokeStyle='#202b3c';x.lineWidth=7;x.beginPath();x.moveTo(-27,shirtY);x.lineTo(27,shirtY);x.lineTo(23,ground-48);x.lineTo(-22,ground-48);x.closePath();x.fill();x.stroke();
  line(-8,ground-48,-21+walk*16,ground-8,'#202b3c',8);line(-21+walk*16,ground-8,-33,ground-5,'#202b3c',7);
  line(8,ground-48,23-walk*16,ground-8,'#202b3c',8);line(23-walk*16,ground-8,35,ground-5,'#202b3c',7);
  // White face and signature red knit beanie (no colored body/head).
  circle(0,headY,34,'#fff');x.strokeStyle='#202b3c';x.lineWidth=6;x.beginPath();x.arc(0,headY,34,0,TAU);x.stroke();
  round(-35,headY-31,70,18,8,'#ef4854');round(-29,headY-52,58,27,14,'#ef4854');
  line(-26,headY-28,26,headY-28,'#b52d3b',3);
  circle(-11,headY+1,3,'#202b3c');circle(11,headY+1,3,'#202b3c');
  x.strokeStyle='#202b3c';x.lineWidth=2.5;x.beginPath();x.arc(0,headY+8,8,.18,Math.PI-.18);x.stroke();
  x.restore();
}
function drawProp(scene,phase,t){
  const words=[scene.setting,scene.action,...scene.props].join(' ').toLowerCase();
  const px=850+Math.sin(phase*TAU)*18,py=430+Math.sin(t*2)*4;
  if(/cầu|trái đất|hành tinh|globe|planet|sphere/.test(words)){
    circle(px,py,72,'#dff7fb');x.strokeStyle='#42bfd7';x.lineWidth=4;x.beginPath();x.arc(px,py,72,0,TAU);x.stroke();
    x.strokeStyle='rgba(38,159,190,.7)';x.lineWidth=3;x.beginPath();x.ellipse(px,py,33,72,0,0,TAU);x.stroke();x.beginPath();x.ellipse(px,py,72,25,0,0,TAU);x.stroke();
    // Small land shapes make the sphere read as a globe, without writing labels.
    x.fillStyle='#67c99b';x.beginPath();x.ellipse(px-22,py-18,17,10,-.5,0,TAU);x.fill();x.beginPath();x.ellipse(px+28,py+20,14,9,.6,0,TAU);x.fill();
  }else if(/điện thoại|phone|app|màn hình|screen|công nghệ|tool/.test(words)){
    round(px-38,py-67,76,132,14,'#26364a');round(px-31,py-59,62,115,9,'#fff');round(px-21,py-43,42,5,3,'#43c4de');round(px-21,py-29,42,4,2,'#b8d9e0');circle(px,py+43,4,'#43c4de');
  }else if(/bàn|cafe|cà phê|desk|book|sách/.test(words)){
    round(px-73,py-19,146,16,7,'#e9f4f6');line(px-54,py-3,px-62,py+55,'#54717e',6);line(px+54,py-3,px+62,py+55,'#54717e',6);
    round(px-27,py-48,54,29,4,'#fff');x.strokeStyle='#ef5961';x.lineWidth=3;x.strokeRect(px-27,py-48,54,29);
  }else{
    // A scene-specific geometric idea marker, not a generic title/card.
    circle(px,py-8,58,'#fff');x.strokeStyle='#49c5dc';x.lineWidth=4;x.beginPath();x.arc(px,py-8,58,0,TAU);x.stroke();
    line(px-25,py-8,px+24,py-8,'#ed5962',5);line(px,py-33,px,py+22,'#ed5962',5);
    circle(px,py-8,8,'#ffd84e');
  }
}
function draw(ms){
 const seconds=(ms/1000)%D,whole=seconds/D*S.length,index=Math.min(S.length-1,Math.floor(whole)),u=whole-index,scene=S[index];
 drawGrid();
 // Scene transitions move the same hero across the set, preserving identity.
 const from=300+(index%3)*110,to=520+(index%3)*100,enter=Math.min(1,u*3),cx=from+(to-from)*enter;
 const action=(scene.action||'').toLowerCase(),pose=/vẫy|chào|wave/.test(action)?'wave':'walk';
 drawProp(scene,u,seconds);drawHero(cx,514,seconds,pose);
 // No AI-invented headings/captions are drawn into the scene; subtitles are
 // added once by the existing post renderer when the user enables them.
 requestAnimationFrame(draw)
}
requestAnimationFrame(draw);
</script></body></html>'''
    return html.replace("__SCENES__", serialized).replace("__DURATION__", str(max(1, int(duration_s))))
