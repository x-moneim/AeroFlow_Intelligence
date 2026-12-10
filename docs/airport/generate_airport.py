"""Original fictional airport vector assets. Standard-library Python only."""
from pathlib import Path
import math, json, random
O=Path(__file__).resolve().parent
W,H=6000,3600; OX,OY=2200,1300; CX,CY=3000,1800; RX,RY=2820,1660
G=[430,570,710,850,990,1130]
COL=['#22d3ee','#fb923c','#22d3ee','#fb923c','#84e36c','#f879c4','#ffe46e','#c4a1ff','#fb7185','#80aaff']
def world(x,y):return (x+OX,y+OY)
def edge(y,side):return round(CX+side*RX*math.sqrt(1-((y-CY)/RY)**2)-OX,3)
# All geometry is defined in airport-local coordinates, then exported in world coordinates.
# One shared apron spine; each stand has one access stem and two turn variants.
P=[]
def addpath(id,kind,cmd,variant='forward',color=None):
    pts=[]; length=0; boundaries=[]
    for c in cmd:
        if c[0]=='M':pts.append(tuple(c[1:]));boundaries.append(0);continue
        a=pts[-1]; b=tuple(c[-2:]); k=tuple(c[1:3]); n=max(1,math.ceil((math.dist(a,b) if c[0]=='L' else math.dist(a,k)+math.dist(k,b))/7))
        for j in range(1,n+1):
            t=j/n
            pts.append(tuple((1-t)*a[i]+t*b[i] if c[0]=='L' else (1-t)**2*a[i]+2*(1-t)*t*k[i]+t*t*b[i] for i in range(2)))
        boundaries.append(len(pts)-1)
    arr=[]
    for i,(x,y) in enumerate(pts):
        if i:length+=math.dist(pts[i-1],pts[i])
        arr.append(dict(x=round(x+OX,3),y=round(y+OY,3),distance=round(length,3)))
    d=' '.join(' '.join(map(str,c)) for c in cmd)
    p=dict(path_id=id,variant=variant,path_type=kind,color=color or COL[int(id[1:])-1],svg_d_local=d,waypoints=arr,length=arr[-1]['distance'],segment_end_indices=boundaries);P.append(p);return p
# Long visible airborne approach and departure. Touchdown and takeoff are fictional markers.
a=addpath('P01','ARRIVAL',[('M',edge(1460,-1),160),('L',220,160),('L',440,160),('L',1320,160)])
d=addpath('P02','DEPARTURE',[('M',220,840),('L',1180,840),('L',1380,840),('L',edge(2140,1),840)])
# Arrival runs east around the apron, then west on the common lane. Departure uses the west-side loop.
ta=addpath('P03','ARRIVAL_TAXI',[('M',1320,160),('L',1410,160),('Q',1470,160,1470,220),('L',1470,340),('Q',1470,400,1410,400)]+[('L',x+38,400) for x in reversed(G)])
td=addpath('P04','DEPARTURE_TAXI',[('M',G[-1]-38,400)]+[('L',x-38,400) for x in reversed(G[:-1])]+[('L',190,400),('Q',130,400,130,460),('L',130,780),('Q',130,840,190,840),('L',220,840)])
# Curves connect the same vertical stem to the westbound lane; park nose-down, then flip at the same point.
for i,x in enumerate(G):
    id=f'P{i+5:02}'
    addpath(id,'GATE',[('M',x+38,400),('Q',x,400,x,438),('L',x,505)],'arrival')
    addpath(id,'GATE',[('M',x,505),('L',x,438),('Q',x,400,x-38,400)],'departure')
by={(p['path_id'],p['variant']):p for p in P}
def ix(p,x,y):
    X,Y=world(x,y); j=min(range(len(p['waypoints'])),key=lambda j:math.hypot(p['waypoints'][j]['x']-X,p['waypoints'][j]['y']-Y)); q=p['waypoints'][j]; assert math.hypot(q['x']-X,q['y']-Y)<.002,(p['path_id'],x,y);return j
a['phase_markers']=[dict(index=ix(a,440,160),phase='LANDED',on_ground=True)]
d['phase_markers']=[dict(index=ix(d,1180,840),phase='TAKEOFF',on_ground=False)]
def seg(p,i=0,j=None):return dict(path_id=p['path_id'],variant=p['variant'],from_index=i,to_index=len(p['waypoints'])-1 if j is None else j)
layout=dict(schema_version='2.0',airport_id='APT01',name='AeroFlow — fictional airport',coordinate_system=dict(type='LOCAL_XY',width=W,height=H,origin='TOP_LEFT',x_direction='RIGHT',y_direction='DOWN',unit='map_unit',heading_convention='0=up, 90=right, clockwise',not_georeferenced=True),airport_offset=dict(x=OX,y=OY),airport_viewbox=[2100,1180,1800,1200],radar_viewbox=[0,0,W,H],radar_zone=dict(shape='ellipse',cx=CX,cy=CY,rx=RX,ry=RY),runways=[dict(runway_id='RWY_ARR',purpose='ARRIVAL',path_id='P01'),dict(runway_id='RWY_DEP',purpose='DEPARTURE',path_id='P02')],gates=[],route_templates=[],shared_resources=['APRON_SPINE'],default_preview_gate_dwell_seconds=8)
for i,x in enumerate(G):
    id=f'P{i+5:02}'; gid=f'G{i+1:02}'; X,Y=world(x,505)
    layout['gates'].append(dict(gate_id=gid,x=X,y=Y,path_id=id,type='SINGLE_ENTRY_STAND',arrival_heading_deg=180,departure_heading_deg=0))
    r=dict(gate_id=gid,arrival=[seg(a),seg(ta,j=ix(ta,x+38,400)),seg(by[id,'arrival'])],departure=[seg(by[id,'departure']),seg(td,i=ix(td,x-38,400)),seg(d)])
    layout['route_templates'].append(r)
    for chain in [r['arrival'],r['departure'],[r['arrival'][-1],r['departure'][0]]]:
        for s,t in zip(chain,chain[1:]):
            q=by[s['path_id'],s['variant']]['waypoints'][s['to_index']];v=by[t['path_id'],t['variant']]['waypoints'][t['from_index']];assert math.hypot(q['x']-v['x'],q['y']-v['y'])<.002
for p in P:
    p['resources']={'P01':['RWY_ARR'],'P02':['RWY_DEP'],'P03':['ARRIVAL_TAXI','APRON_SPINE'],'P04':['APRON_SPINE','DEPARTURE_TAXI']}.get(p['path_id'],['APRON_SPINE',f'G{int(p["path_id"][1:])-4:02}'])
    for q,v in zip(p['waypoints'],p['waypoints'][1:]):assert math.hypot(q['x']-v['x'],q['y']-v['y'])<=7.003
(O/'airport_layout.json').write_text(json.dumps(layout,indent=2)+'\n');(O/'paths.json').write_text(json.dumps(dict(schema_version='2.0',coordinate_system='LOCAL_XY',max_waypoint_spacing=7,paths=P),indent=2)+'\n')
# Vector art. Airport is one group within a much larger fictional radar world.
S=[]
def ap(s):S.append(s)
def rect(x,y,w,h,f,st='none',r=0,ex=''):ap(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{f}" stroke="{st}" {ex}/>')
def path(d,st,w,f='none',ex=''):ap(f'<path d="{d}" stroke="{st}" stroke-width="{w}" fill="{f}" stroke-linejoin="round" stroke-linecap="round" {ex}/>')
def text(x,y,t,size=14,fill='#e6e9dd',ex=''):ap(f'<text x="{x}" y="{y}" fill="{fill}" font-family="Arial,sans-serif" font-size="{size}" {ex}>{t}</text>')
def circle(x,y,r,f,ex=''):ap(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}" {ex}/>')
ap(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}"><title>AeroFlow | fictional airport</title>')
ap('''<defs>
<linearGradient id="land" x2=".75" y2="1"><stop stop-color="#7b8a60"/><stop offset=".5" stop-color="#718456"/><stop offset="1" stop-color="#8e9565"/></linearGradient>
<linearGradient id="water" x2=".7" y2="1"><stop stop-color="#648d8b"/><stop offset="1" stop-color="#426d73"/></linearGradient>
<linearGradient id="roof" x2=".15" y2="1"><stop stop-color="#e7e5d9"/><stop offset=".55" stop-color="#c9cbc0"/><stop offset="1" stop-color="#afb4ab"/></linearGradient>
<linearGradient id="glass" x2="0" y2="1"><stop stop-color="#8fa8a8"/><stop offset="1" stop-color="#455e64"/></linearGradient>
<pattern id="terrain" width="88" height="67" patternUnits="userSpaceOnUse"><path d="M-15 50L95 10M-15 66L95 26" stroke="#e4d9a9" stroke-width="12" opacity=".055"/><path d="M8 9h2m40 19h2m19 28h4" stroke="#384e35" stroke-width="2" opacity=".15"/></pattern>
<pattern id="slabs" width="40" height="40" patternUnits="userSpaceOnUse"><rect width="40" height="40" fill="#bcbfb6"/><path d="M0 0H40V40" stroke="#999d94" stroke-width=".7" fill="none"/><path d="M2 2H38" stroke="#e0dfd6" stroke-width=".6"/></pattern>
<pattern id="tarmac" width="21" height="19" patternUnits="userSpaceOnUse"><rect width="21" height="19" fill="#45494a"/><circle cx="3" cy="7" r=".6" fill="#707572" opacity=".5"/><circle cx="13" cy="15" r=".5" fill="#242e2c" opacity=".4"/></pattern>
</defs>''')
rect(0,0,W,H,'url(#land)');rect(0,0,W,H,'url(#terrain)')
# World landscape: abstract farmland and river, no real-world map data.
rng=random.Random(88)
for y in range(0,H,250):
    for x in range(0,W,310):
        if 1940<x<3900 and 1000<y<2500:continue
        if rng.random()<.72:
            ww=rng.randint(150,285);hh=rng.randint(105,210);c=rng.choice(['#a4a16c','#939b68','#85925f','#b0a575','#7c8d5d','#9e9c69'])
            path(f'M{x+12} {y+9}l{ww} -6 -14 {hh} -{ww-12} 8Z','none',0,c,'opacity=".52"')
            if rng.random()<.34:
                for k in range(20,ww-10,22):path(f'M{x+k} {y+18}l-8 {hh-21}','#c2bb8b',1.5,ex='opacity=".22"')
path('M-120 2900 Q550 2500 850 2660 T1500 2880 T2200 3100 T3350 3020 T4250 2670 T5150 2750 T6150 2450','#748f72',155)
path('M-120 2900 Q550 2500 850 2660 T1500 2880 T2200 3100 T3350 3020 T4250 2670 T5150 2750 T6150 2450','url(#water)',108)
for dd in ['M0 1020 Q1100 900 1870 1240 T4200 1120 T6000 1050','M1600 0 Q1540 900 1670 1600 T1530 3600','M4560 0 Q4370 1000 4510 1800 T4650 3600']:
    path(dd,'#9d9e87',19);path(dd,'#6a7066',13);path(dd,'#d7d4c2',1,ex='stroke-dasharray="18 20"')
# Airport grounds, local group.
ap(f'<g id="airport" transform="translate({OX} {OY})">')
rect(-75,-70,1750,1150,'#829361','#a5ad83',22);rect(-75,-70,1750,1150,'url(#terrain)',r=22)
# mown grass strips and drainage detail
for yy in [42,67,92,117,205,230,255,280,305,735,760,785,900,925,950]:rect(190,yy,1220,11,'#a2ad78',ex='opacity=".22"')
# Small woodland clusters confined away from roads and movement areas.
for cx,cy,rx,ry,n in [(60,65,90,55,34),(1540,60,72,60,32),(1540,720,45,67,24),(45,950,75,45,30),(1520,960,100,55,35),(850,1010,170,45,46),(60,600,35,100,32)]:
    for _ in range(n):
        a0=rng.random()*math.tau;r=math.sqrt(rng.random());xx=round(cx+rx*r*math.cos(a0),1);yy=round(cy+ry*r*math.sin(a0),1);sz=round(rng.uniform(5,11),1)
        circle(xx+2,yy+3,sz,'#3b4d32','opacity=".34"');circle(xx,yy,sz,rng.choice(['#49663b','#557541','#5c783f','#657d45']));circle(xx-1.5,yy-2,sz*.52,'#8c9b60','opacity=".55"')
# Asphalt taxi geometry; apron spine shared by both movement directions.
for p in (ta,td):
    path(p['svg_d_local'],'#959b8c',55);path(p['svg_d_local'],'#777d77',46)
# apron pavement and gate stands
rect(296,369,1008,197,'#92978a',r=15);rect(304,377,992,182,'url(#slabs)',r=11)
for i,x in enumerate(G):
    rect(x-54,448,108,107,'#b2b6ae','#a2a79b',3)
    path(f'M{x-55} 450V554H{x+55}V450','#a36e64',1.3)
    path(f'M{x-23} 505H{x+23}','#f3d27c',3)
    for k in ('arrival','departure'):path(by[f'P{i+5:02}',k]['svg_d_local'],'#d3aa49',1.65)
    text(x,544,f'G{i+1:02}',15,'#555f56','text-anchor="middle" font-weight="700"')
# Draw common lane centerline on top of the apron.
for p in (ta,td):path(p['svg_d_local'],'#e7c267',2.4)
# runway shoulder, markings, touchdown zones, edge lamps
for yy,name in [(160,'ARRIVAL RUNWAY'),(840,'DEPARTURE RUNWAY')]:
    rect(198,yy-43,1204,86,'#92998b',r=3);rect(207,yy-35,1186,70,'url(#tarmac)','#c5c8bd',2)
    for dy in [-30,30]:path(f'M213 {yy+dy}H1387','#e4e6dd',1.7)
    path(f'M256 {yy}H1342','#f0f0e8',2.6,ex='stroke-dasharray="28 22"')
    for xx in [221,1354]:
        for dy in [-24,-17,-10,10,17,24]:rect(xx,yy+dy-2,25,4,'#eeeee6')
    for xx in [330,1190]:
        rect(xx,yy-22,38,6,'#eeeee6');rect(xx,yy+16,38,6,'#eeeee6')
    for xx in range(212,1390,34):
        for dy in [-38,38]:circle(xx,yy+dy,1.65,'#e7e9c9')
    # labels off pavement, restrained.
    text(800,yy-55,name,18,'#e9eddf','text-anchor="middle" font-weight="700" letter-spacing="3"')
# terminal with roof structures, jet bridges, glass facade. All below gate stops.
rect(320,566,960,119,'#40503e',r=5,ex='opacity=".34" transform="translate(6 9)"');rect(320,566,960,119,'url(#roof)','#e6e6db',5)
rect(342,576,916,12,'#aeb7ad');rect(335,653,930,24,'url(#glass)',r=2)
for xx in range(341,1260,22):path(f'M{xx} 654V676','#b7c5bb',1)
for xx in [375,515,655,925,1065,1205]:
    rect(xx,604,46,23,'#b0b6ab','#e0e1d5',3)
    for k in range(4):path(f'M{xx+6+k*10} 609v12','#8c9a92',1.2)
rect(695,581,210,67,'#e2e2d6','#a6afa2',3);text(800,621,'TERMINAL',20,'#53615a','text-anchor="middle" font-weight="700" letter-spacing="3"')
for x in G:
    path(f'M{x+38} 573V548L{x+18} 533','#7f8a82',13);path(f'M{x+38} 573V548L{x+18} 533','#d6d9ce',10);rect(x+29,561,18,14,'#c9cec3','#a8b0a5',2)
# access road and curb front. Parked vehicle details not in airside.
path('M1580 711H1275Q1250 711 1225 727H370Q300 727 300 705V692H1300Q1340 692 1340 715','#a4a99a',34)
path('M1580 711H1275Q1250 711 1225 727H370Q300 727 300 705V692H1300Q1340 692 1340 715','#606864',25)
path('M1580 711H1275Q1250 711 1225 727H370Q300 727 300 705V692H1300Q1340 692 1340 715','#d6d8ce',1.3,ex='stroke-dasharray="12 10"')
for xx in [352,1126]:
    rect(xx,747,120,43,'#636a65','#9ea69a',5)
    for k in range(1,10):path(f'M{xx+k*12} 750V763M{xx+k*12} 775V787','#d1d4c9',1)
    for k in [1,4,7]:rect(xx+k*12+2,751,8,11,rng.choice(['#ced3cc','#526b70','#d9d2c5']),r=2)
# side operations building and tower, no movement path intersection
rect(1340,535,92,95,'#9daba0',r=8);rect(1350,544,72,77,'#bfc4ba','#d6d8cc',4);circle(1386,574,22,'#7b8b82');circle(1386,574,16,'#516b70');circle(1386,574,12,'#d9dcd0');circle(1386,574,3,'#9eaca1')
text(1386,614,'TOWER',10,'#59665d','text-anchor="middle"')
ap('</g>');ap('</svg>')
base='\n'.join(S);(O/'airport.svg').write_text(base+'\n');(O/'airport_closeup.svg').write_text(base.replace('viewBox="0 0 6000 3600" width="6000" height="3600"','viewBox="2100 1180 1800 1200" width="1800" height="1200"',1)+'\n')
# Optional overlay in the same coordinate system. Draw shared lane only once with dual colors dashed.
S=[];ap('<g id="radar-overlay">')
for frac in [.25,.5,.75,1]:ap(f'<ellipse cx="{CX}" cy="{CY}" rx="{RX*frac}" ry="{RY*frac}" fill="none" stroke="#eff6e6" stroke-width="{5 if frac==1 else 2}" stroke-dasharray="{24 if frac==1 else 13} 14" opacity="{.8 if frac==1 else .34}"/>')
path(f'M{CX-RX} {CY}H{CX+RX}M{CX} {CY-RY}V{CY+RY}','#e9f0de',2,ex='opacity=".20" stroke-dasharray="16 20"');text(CX,CY-RY+65,'RADAR COVERAGE',44,'#f0f4e9','text-anchor="middle" font-weight="700" letter-spacing="7"');ap('</g>')
rad='\n'.join(S)
S=[];ap(f'<g id="route-overlay" transform="translate({OX} {OY})">')
for p in P:
    c=p['color'];dd=p['svg_d_local'];kind=p['path_type']; v=p['variant']; width=5 if kind=='GATE' else 6
    if v=='departure' and kind=='GATE':path(dd,c,3,ex='stroke-dasharray="5 4"')
    else:path(dd,'#20332b',width+4,ex='opacity=".7"');path(dd,c,width,ex='opacity=".94"' + (' stroke-dasharray="12 7"' if p['path_id']=='P04' else ''))
    # Dots at exact sampled points, every 4th on straights plus segment boundaries.
    idx=set(range(0,len(p['waypoints']),4))|set(p['segment_end_indices'])
    for j in sorted(idx):
        q=p['waypoints'][j];circle(round(q['x']-OX,3),round(q['y']-OY,3),2.7,'#fff',f'stroke="{c}" stroke-width="1.1"')
for xx,yy,label,c in [(850,142,'P01',COL[0]),(850,821,'P02',COL[1]),(1420,360,'P03',COL[2]),(175,590,'P04',COL[3])]+[(x+29,469,f'P{i+5:02}',COL[i+4]) for i,x in enumerate(G)]:
    rect(xx-22,yy-13,44,24,'#20332b',c,5);text(xx,yy+4,label,14,c,'text-anchor="middle" font-weight="700"')
for x in G:circle(x,505,6,'#20332b','stroke="#f5f5df" stroke-width="2"')
ap('</g>'); overlay='\n'.join(S)
(O/'airport_paths.svg').write_text(base.replace('</svg>',rad+'\n'+overlay+'\n</svg>')+'\n');(O/'airport_paths_closeup.svg').write_text((O/'airport_paths.svg').read_text().replace('viewBox="0 0 6000 3600" width="6000" height="3600"','viewBox="2100 1180 1800 1200" width="1800" height="1200"',1))
print('Validated:',len(set(p['path_id'] for p in P)),'logical paths;',len(P),'direction variants;',sum(len(p['waypoints']) for p in P),'waypoints; 12 connected gate journeys.')
