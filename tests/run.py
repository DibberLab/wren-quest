#!/usr/bin/env python3
"""Wren Quest test suite.

    python3 tests/run.py              # every suite
    python3 tests/run.py layout golf  # just these

Suites: world, golf, flows, layout, stress. Needs Python 3 and Playwright
(pip install playwright && playwright install chromium). Set CHROME to use an
installed Chrome instead (e.g. CHROME=/usr/bin/google-chrome), and WQ_GAME
to test another copy of the game file.

The runner copies site/index.html to a temp folder, injects tests/hook.js right
after the top-level `requestAnimationFrame(frame);` line so tests can reach the game's internals,
and drives it headless. Nothing here is served or shipped.
"""
import asyncio, os, sys, tempfile, time, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
GAME = pathlib.Path(os.environ['WQ_GAME']) if os.environ.get('WQ_GAME') else ROOT / 'site' / 'index.html'
HOOK = ROOT / 'tests' / 'hook.js'
ANCHOR = '\nrequestAnimationFrame(frame);\n'

def build_copy():
    src = GAME.read_text()
    if src.count(ANCHOR) != 1:
        sys.exit('tests: expected exactly one top-level requestAnimationFrame(frame); line in site/index.html')
    out = src.replace(ANCHOR, ANCHOR + HOOK.read_text() + '\n', 1)
    # the game's fonts come from Google Fonts, which a test machine may not reach; a fallback font measures narrower and hides
    # text that collides in the real one. So the copy carries both fonts (tests/fonts, SIL Open Font License) inline.
    import base64
    fd = pathlib.Path(__file__).parent / 'fonts'
    ff = ''.join("@font-face{font-family:'%s';src:url(data:font/woff2;base64,%s)}" % (n, base64.b64encode((fd / f).read_bytes()).decode()) for n, f in (('Press Start 2P', 'press-start-2p.woff2'), ('Silkscreen', 'silkscreen.woff2')))
    out = out.replace('</head>', '<style>' + ff + '</style></head>', 1)
    d = tempfile.mkdtemp(prefix='wq-test-')
    p = pathlib.Path(d) / 'index.html'
    p.write_text(out)
    return p.as_uri() + '?api=off'   # never call the live relay from tests; live talk is tested with a fake talkPost

# ---------------------------------------------------------------- JS helpers
PRE = """const Q=window.__WQ,T=n=>{for(let i=0;i<n;i++)Q.tick()},K=Q.K,
press=k=>{K[k]=1;T(1);K[k]=0;T(1)},
adv=()=>{for(let i=0;i<120&&['dialog','hold','fade'].includes(Q.G.mode);i++){K.KeyJ=1;T(1);K.KeyJ=0;T(20)}},
fresh=()=>{Q.S=Q.newState();Q.G.bf={};Q.S.items.sword=1;Q.S.items.disc_putt=1;Q.S.maxHp=20;Q.S.hp=20;Q.G.mode='play';Q.G.dlg=null;Q.G.duel=null;Q.G.golf=null;Q.G.lastDuelT=1e12;Q.G.duelPending=0},  // lastDuelT in the future: no random duels in tests
waitDun=()=>{for(let i=0;i<400&&Q.G.room.kind!=='dun';i++){if(['dialog','hold'].includes(Q.G.mode))adv();T(1)}for(let i=0;i<80&&Q.G.mode!=='play';i++){adv();T(1)}},
toOpts=()=>{for(let i=0;i<400;i++){const d=Q.G.dlg;if(!d)return;const last=d.pi===d.pages.length-1;if(d.opts&&last&&d.ch>=d.len)return;if(d.ch>=d.len)press('KeyJ');else T(1)}},
onTee=()=>{const e=Q.G.tee;if(!e)return false;Q.P.x=e.c*16;Q.P.y=e.w*16-4;Q.P.z=0;e.arm=1;T(1);return true},
go=(x,y)=>{const rm=Q.genScreen(x,y);Q.setRoom(rm);Q.G.duelPending=0;Q.G.mode='play';Q.G.dlg=null;Q.G.ents=[];Q.G.npcs=[];Q.G.picks=[];Q.G.banner=null;Q.G.floats=[];return rm};"""

WORLD = PRE + r"""
const bad=[],WALK=Q.WALK;
// tee boxes: every hole has one; holes 1-3 open, later ones ringed by the gate their number calls for; the tee is reachable once the ring opens
for(const h of Q.HOLES){const [x,y]=h.key.split(',').map(Number),rm=Q.genScreen(x,y),e=rm.tee;if(!e){bad.push('hole '+h.n+' has no tee box');continue}const want=Q.TEE_GATE(h.n);if((e.gate||null)!==want)bad.push('hole '+h.n+' tee gate '+e.gate+', wanted '+want);
  const t2=rm.t.map(v=>v===Q.TH||v===Q.SG||v===Q.EY||v===Q.OS?0:v);if(!Q.reachFromExits(t2)[e.w*16+e.c])bad.push('hole '+h.n+' tee cannot be reached')}
// curve rooms: every hole from 2 has one; some curved throw reaches the eye, no straight throw does
{const out=[];
 const sim=(t,x,y,vx,vy,cv,D)=>{let s={x,y,vx,vy,t:0};for(let i=0;i<D.t;i++){s.t++;const f=s.t/D.t;if(cv){const a=cv*Math.max(0,1-s.t/Q.TUNE.curve.frames),c=Math.cos(a),sn=Math.sin(a),nx=s.vx*c-s.vy*sn;s.vy=s.vx*sn+s.vy*c;s.vx=nx}
   if(f>0.55){const a=-D.fade*0.25*((f-0.55)/0.45),c=Math.cos(a),sn=Math.sin(a),nx=s.vx*c-s.vy*sn;s.vy=s.vx*sn+s.vy*c;s.vx=nx}s.x+=s.vx;s.y+=s.vy;
   if(Math.hypot(s.x-96,s.y-24)<9)return true;const c=Math.floor(s.x/16),w=Math.floor(s.y/16);if(c<0||c>15||w<0||w>10)return false;if(Q.blocksShot(t[w*16+c]))return false}return false};
 for(let n=2;n<=27;n++){const dg=Q.genDungeon(Q.HD0+n),rm=dg.list.find(o=>o.curve);if(!rm){bad.push('hole '+n+' has no curve room');continue}Q.S.dun[Q.HD0+n]=Q.S.dun[Q.HD0+n]||{unl:[],keys:[],vis:[]};const t=Q.dunTiles(rm);
   let curved=0,straight=0;const discs=['disc_putt'];for(const k of discs){const D=Q.ITEMS[k];
   for(let w=1;w<10;w++)for(let c=1;c<15;c++){if(!Q.WALK.has(t[w*16+c]))continue;const x=c*16+8,y=w*16+8;
     for(const [dx,dy] of [[0,-1],[1,0],[0,1],[-1,0],[1,1],[1,-1],[-1,1],[-1,-1]]){const l=Math.hypot(dx,dy);if(sim(t,x,y,dx/l*D.sp,dy/l*D.sp,0,D))straight++;
       if(Math.abs(dx)+Math.abs(dy)===1)for(let cv=-1;cv<=1.001;cv+=0.1){if(Math.abs(cv)<0.05)continue;if(sim(t,x,y,dx*D.sp,dy*D.sp,cv*Q.TUNE.curve.turn,D))curved++}}}}
   if(!curved)bad.push('hole '+n+' curve room cannot be solved');if(straight)bad.push('hole '+n+' curve room falls to a straight throw ('+straight+')')}}
// block puzzles: every block room has its own pillar layout that the solver can finish, with a real route
{let nb=0;for(let n=1;n<=27;n++){const D=Q.DUN[Q.HD0+n];if(Q.HOLE_PUZ[Q.holeBiome(Q.HOLES[n-1])]!=='block')continue;const dg=D.dg||Q.genDungeon(Q.HD0+n);const o=(dg.list||[]).find(r=>r.puz==='block');if(!o){bad.push('hole '+n+' block room missing');continue}
  const tt=Q.dunTiles(o);nb++;if(!o.bp||o.bp.n<Q.TUNE.puz.block.pushes)bad.push('hole '+n+' block plan too easy or missing ('+(o.bp&&o.bp.n)+')');else if(!Q.blockSolve(tt,o.bp.b,o.bp.g,[7,5]))bad.push('hole '+n+' block puzzle cannot be solved');
  if(o.bp&&o.bp.pil.some(([c,w])=>c===7||c===8||w===5))bad.push('hole '+n+' a pillar blocks the cross corridor')}}
// overworld: every exit reaches every other (jumps over up to 3 water/lava/hurdle tiles; rune pillars count as open)
for(let y=0;y<Q.WH;y++)for(let x=0;x<Q.WW;x++){const t=Q.genScreen(x,y).t.slice();for(let i=0;i<176;i++)if(t[i]===Q.RP)t[i]=0;
  const ok=v=>WALK.has(v)||v===4||v===5,J=new Set([Q.WA,Q.LV,Q.HU]);let s0=-1;for(let i=0;i<176&&s0<0;i++){const c=i%16,w=i>>4;if((c===0||c===15||w===0||w===10)&&ok(t[i]))s0=i}if(s0<0)continue;
  const seen=new Set([s0]),q=[s0];while(q.length){const i=q.pop(),c=i%16,w=i>>4;for(const [dx,dy] of [[0,1],[1,0],[0,-1],[-1,0]])for(let k=1;k<=4;k++){const nc=c+dx*k,nw=w+dy*k;if(nc<0||nc>15||nw<0||nw>10)break;const j=nw*16+nc;if(ok(t[j])){if(!seen.has(j)){seen.add(j);q.push(j)}break}if(!J.has(t[j]))break}}
  for(let i=0;i<176;i++){const c=i%16,w=i>>4;if((c===0||c===15||w===0||w===10)&&ok(t[i])&&!seen.has(i)){bad.push('overworld exit cut off at '+x+','+y);break}}}
// dungeons: holes, throne, side dungeons
Q.S=Q.newState();const dl=[];for(let n=1;n<=27;n++)dl.push(Q.HD0+n);dl.push(Q.NDUN);
for(const d of dl){Q.S.dun[d]={unl:[],keys:[],item:0,boss:0,hc:0,vis:[]};const g=Q.genDungeon(d);if(!g.boss)bad.push('no boss in dungeon '+d);if(g.list.length<8)bad.push('dungeon '+d+' has '+g.list.length+' rooms')}
for(const k in Q.CAVES){const cv=Q.CAVES[k];if(cv&&cv.sid!==undefined){try{const g=Q.genSide(20+cv.sid);if(!g||!g.list||!g.list.length)bad.push('side dungeon '+cv.sid)}catch(e){bad.push('side dungeon '+cv.sid+' threw '+e.message)}}}
// caverns: every screen joined up
Q.CAVS.forEach((C,i)=>{const first=[...C.cells.keys()][0],seen=new Set([first]),q=[first];while(q.length){const k=q.pop(),[x,y]=k.split(',').map(Number);for(const [dx,dy] of [[0,1],[1,0],[0,-1],[-1,0]]){const k2=(x+dx)+','+(y+dy);if(!C.cells.has(k2)||seen.has(k2))continue;if(C.open.has(k+'|'+k2)||C.open.has(k2+'|'+k)){seen.add(k2);q.push(k2)}}}if(seen.size!==C.cells.size)bad.push('cavern '+i+': '+(C.cells.size-seen.size)+' screens unreachable')});
return {checks:Q.WW*Q.WH+dl.length+Q.CAVS.length,bad};"""

GOLF = PRE + r"""
const bad=[],out=[];
const aimFor=(lie,mk,cv)=>{const Tg=Math.hypot(mk.x-lie.x,mk.y-lie.y),base=Math.atan2(mk.y-lie.y,mk.x-lie.x);let a=base,D=Tg;for(let i=0;i<5;i++){const e=Q.golfPath(lie.x,lie.y,a,D,cv),ch=Math.hypot(e.x-lie.x,e.y-lie.y)||1;a-=Math.atan2(e.y-lie.y,e.x-lie.x)-base;D*=Tg/ch}return{a,D}};
// the bot only carries the discs a player has by that hole (putter, plus each keeper's drop up to it), and throws through the game's own flight (golfSim)
const bagFor=n=>['disc_putt'].concat(Object.entries(Q.TUNE.golf.discAt).filter(([k])=>+k<=n).map(([,d])=>d)).map(k=>Q.TUNE.golf.discs[k]);
const choose=(c,lie,bag)=>{let best=null,bd=1e9;const dB=Math.hypot(c.bk.x-lie.x,c.bk.y-lie.y),lk=Q.golfLieAt(c,lie.x,lie.y)==='rough'?Q.TUNE.golf.hole.rough:1;
  for(const gd of bag)for(let r=Math.min(gd.max*(c.rangeK||1)*lk,dB+10);r>=20;r-=Math.max(10,r*0.12))for(let da=-1.1;da<=1.1;da+=0.07){const ang=Math.atan2(c.bk.y-lie.y,c.bk.x-lie.x)+da,mk={x:lie.x+Math.cos(ang)*r,y:lie.y+Math.sin(ang)*r};
    for(const sh of [-0.75,0,0.75]){const cv=sh*gd.cv+(gd.turn||0),s=aimFor(lie,mk,cv),res=Q.golfSim(c,lie,s.a,s.D,cv,gd);if(res.kind!=='in'&&res.kind!=='lie')continue;const d=res.kind==='in'?-1:Math.hypot(c.bk.x-res.x,c.bk.y-res.y);if(d<bd){bd=d;best=res}}}return best};
const feats={};
for(const h of Q.HOLES){if(h.par<3||h.par>4)bad.push('hole '+h.n+' is par '+h.par);const c=Q.golfCourse(h);for(const t of c.tags)feats[t.split(':')[0]]=(feats[t.split(':')[0]]||0)+1;let lie={x:c.tee.x,y:c.tee.y},st=0,done=0;
  if(Q.golfWet(c,c.tee.x,c.tee.y)||Q.golfOB(c,c.tee.x,c.tee.y)||Q.golfWet(c,c.bk.x,c.bk.y)||Q.golfOB(c,c.bk.x,c.bk.y))bad.push('hole '+h.n+': tee or basket in a hazard');
  if(c.trees.some(t=>Math.hypot(t.x-c.bk.x,t.y-c.bk.y)<t.r+8||Math.hypot(t.x-c.tee.x,t.y-c.tee.y)<t.r+8))bad.push('hole '+h.n+': a tree on the tee or the basket');
  while(st<h.par&&!done){if(Math.hypot(c.bk.x-lie.x,c.bk.y-lie.y)<=Q.PUTT_FT){st++;done=1;break}const r=choose(c,lie,bagFor(h.n));st++;if(!r){break}if(r.kind==='in'){done=1;break}lie={x:r.x,y:r.y}}
  out.push(h.n+':'+(done?st:'X')+'/'+h.par);if(!done||st>h.par)bad.push('hole '+h.n+' not makeable in par by perfect play ('+c.tags.join(',')+')')}
out.push('features '+Object.entries(feats).map(([k,v])=>k+' '+v).join(', '));
return {checks:Q.HOLES.length,bad,info:out.join(' ')};"""

FLOWS = PRE + r"""
const bad=[],ck=(c,m)=>{if(!c)bad.push(m)};let n=0;const step=(c,m)=>{n++;ck(c,m);return !!c};
// new game says the intro

// all pars 3 or 4
step(Q.HOLES.every(h=>h.par===3||h.par===4),'pars are 3 or 4');
// hole loop: tee box -> dungeon -> boss -> golf -> over par replays -> par gives crown + stairs -> exit to the tee screen
fresh();const h=Q.HOLES[0],[hx,hy]=h.key.split(',').map(Number);go(hx,hy);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.banner=null;
step(!!Q.G.tee,'hole 1 tee box exists');if(onTee())waitDun()
step(Q.G.room.kind==='dun'&&Q.G.dn===Q.HD0+1,'sinking hole 1 enters its dungeon');
const b=Q.G.dg.boss;b.t=Q.dunTiles(b);Q.setRoom(b);Q.P.x=112;Q.P.y=124;Q.onEnter();Q.G.mode='play';T(200);const boss=Q.G.ents.find(e=>e.boss);step(!!boss,'boss spawns');
if(boss){boss.inv=0;Q.hitEnemy(boss,99999,boss.x,boss.y);T(140);adv()}step(Q.G.mode==='golf'&&!Q.G.golf.admin,'boss death starts the golf challenge');step(Q.S.items.disc_mid===1,'hole 1 keeper drops the Midrange');
let g=Q.G.golf;if(g){g.strokes=g.c.par+Q.TUNE.golf.pickUp;g.ph='land';g.lt=1;T(3);step(g.ph==='retry'&&!Q.G.ents.some(e=>e.boss&&!e.dead),'picking up over par replays with no boss');T(60);press('KeyJ');step(g.ph==='aim'&&g.tries===2&&g.strokes===0,'replay restarts the hole');
  // three fails cost one heart container
  const mh=Q.S.maxHp;for(let k=0;k<2;k++){g.strokes=g.c.par+3;g.ph='land';g.lt=1;T(3);T(60);press('KeyJ')}step(Q.S.maxHp===mh-2,'third failed try costs a heart container');
  for(let k=0;k<3;k++){g.strokes=g.c.par+3;g.ph='land';g.lt=1;T(3);T(60);press('KeyJ')}step(Q.S.maxHp===mh-2,'a hole never takes a second heart container');
  // putting: aim off for the wind, stop the needle at the distance the slope asks for
  g.lie={x:g.c.bk.x,y:g.c.bk.y+20};g.strokes=0;g.ph='land';g.lt=1;T(3);step(g.ph==='putt','within 30 ft starts the putting mini-game');
  const p=g.pt;T(12);p.aim=p.ideal;press('KeyJ');T(6);step(p.ph==='pow','A starts the putt meter');p.pw=p.E-0.2;press('KeyJ');T(45);step(g.made===1&&g.ph==='done','a putt aimed off for the wind at the right distance is made');
  T(270);adv();T(5)}
step(Q.S.shards.includes(Q.HD0+1)&&[...Q.G.room.t].includes(Q.ST),'par gives the crown piece and opens the stairs');
Q.exitDungeon();T(60);adv();step(Q.G.room.kind==='over'&&Q.G.room.key===h.key,'stairs return to the tee screen');
// disc bag: Q/E picks a disc, range follows the disc, the shortest disc that reaches is picked at each lie, pro shop sells no discs
fresh();go(18,23);Q.S.items.disc_mid=1;Q.S.items.disc_drive=1;Q.S.items.disc_glow=1;Q.startGolf(5);T(3);if(step(!!Q.G.golf,'the hole 5 challenge opens')){const g=Q.G.golf;g.ph='aim';g.t=200;
 step(g.bag.length===4,'the bag holds every disc owned');const d0=Q.golfDist();step(Q.gDisc().max>=d0-Q.PUTT_FT*0.5||Q.gDisc().max===280,'the tee picks a disc that reaches');
 const before=g.di;press('KeyE');step(g.di===(before+1)%4,'E picks the next disc');press('KeyQ');step(g.di===before,'Q picks the previous disc');
 g.di=0;g.mk={x:g.lie.x,y:g.lie.y-200};g.pv=null;press('KeyQ');press('KeyE');g.di=0;press('ArrowUp');step(Math.hypot(g.mk.x-g.lie.x,g.mk.y-g.lie.y)<=120.5,'the putter cannot mark past 120 ft');
 g.lie={x:g.c.bk.x,y:g.c.bk.y+100};Q.golfHome();step(Q.gDisc().nm==='PUTTER','close in, the putter is picked')}
Q.G.golf=null;Q.G.mode='play';step(!Q.shopStock({type:'proshop'},0).some(o=>/^disc_/.test(o.item)),'the pro shop sells no discs');
{const p3=Q.HOLES.filter(h=>h.par===3),early=p3.find(h=>h.n<=2),late=p3.find(h=>h.n>=3);step(Q.golfCourse(early).L===341&&Q.golfCourse(late).L>Q.golfCourse(early).L,'par 3s are 341 ft with the Midrange and grow once the Driver is in reach')}
// walk away: B at the retry screen goes back to the surface; the boss room resumes the challenge with no refight
fresh();{const h2=Q.HOLES[1],[x2,y2]=h2.key.split(',').map(Number);go(x2,y2);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.banner=null;
 Q.S.shards=[Q.HD0+1];if(onTee())waitDun();const d=Q.G.dn,bb=Q.G.dg.boss;bb.t=Q.dunTiles(bb);Q.setRoom(bb);Q.P.x=112;Q.P.y=124;Q.onEnter();Q.G.mode='play';T(200);
 const bs=Q.G.ents.find(e=>e.boss);if(bs){bs.inv=0;Q.hitEnemy(bs,99999,bs.x,bs.y);T(140);adv()}step(Q.G.mode==='golf','hole 2 challenge starts');
 const g2=Q.G.golf;if(g2){g2.strokes=g2.c.par+3;g2.ph='land';g2.lt=1;T(3);T(60);press('KeyL');T(2);step(Q.G.mode==='dialog'&&!Q.G.golf,'B on the retry screen walks away');adv();T(80);adv()}
 step(Q.G.room.kind==='over'&&Q.G.room.key===h2.key,'walking away returns to the tee screen');step(!Q.S.shards.includes(Q.HD0+2),'walking away gives no crown piece');
 Q.enterDungeon(d);T(60);adv();Q.G.mode='play';const b3=Q.G.dg.boss;b3.t=Q.dunTiles(b3);Q.setRoom(b3);Q.P.x=112;Q.P.y=124;Q.onEnter();Q.G.mode='play';T(60);
 step(!Q.G.ents.some(e=>e.boss),'coming back: the keeper stays down');for(let i=0;i<300&&Q.G.mode!=='golf';i++){if(Q.G.mode==='dialog')adv();else T(1)}step(Q.G.mode==='golf'&&Q.G.golf.h.n===2,'coming back resumes the hole challenge (mode '+Q.G.mode+', hp '+Q.S.hp+', room '+Q.G.room.kind+(Q.G.dlg&&Q.G.dlg.pages?', dlg '+Q.G.dlg.pages.flat().join(' ').slice(0,50):'')+')');
 if(Q.G.golf){Q.G.golf.ph='intro';Q.G.golf.t=30;press('KeyL');T(2);step(!Q.G.golf,'B at the tee walks away too');adv();T(80);adv()}}
// story: opening plays on a new game, beats at 1/9/18/27 pieces, throne talk, ending then the win screen
Q.newGame();step(Q.G.mode==='scene'&&Q.G.scene.name==='opening','new game opens with the story');for(let i=0;i<20&&Q.G.mode==='scene';i++){K.Enter=1;T(1);K.Enter=0;T(30)}step(Q.G.mode==='dialog','skipping the opening leads to the first line');
// one-minute opening: putter in hand, first sink on hole 1 opens a practice hole (no heart cost), then the groundskeeper
Q.newGame();Q.G.scene=null;Q.G.mode='play';Q.G.dlg=null;step(Q.S.items.disc_putt===1&&Q.S.sel==='disc_putt'&&!Q.S.items.sword,'a new game starts with the putter in hand');
Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.banner=null;step(!!Q.G.tee,'the first tee box is on the start screen');
if(onTee())for(let i=0;i<200&&Q.G.mode!=='golf';i++)T(1);step(Q.G.mode==='golf'&&Q.G.golf.tut&&Q.G.room.kind==='over','stepping on it opens the practice hole, not the dungeon');
if(Q.G.golf){const g=Q.G.golf,mh=Q.S.maxHp;for(let k=0;k<3;k++){g.strokes=6;Q.golfAfter();step(g.ph==='retry','practice: picking up replays');Q.golfReset()}step(Q.S.maxHp===mh,'missing practice three times costs no heart');
 g.made=1;g.strokes=2;g.ph='done';g.t=120;K.KeyJ=1;T(1);K.KeyJ=0;T(2);step(Q.G.mode==='dialog'&&Q.S.beats.includes('practice'),'finishing practice calls Wren to the groundskeeper')}
Q.G.mode='play';Q.G.dlg=null;Q.setRoom(Q.genScreen(18,23));Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.banner=null;if(onTee())T(200);step(Q.G.mode!=='golf'&&Q.G.room.kind==='over','no sword yet: stepping on it again does not drop into the dungeon');
Q.newGame();Q.G.scene=null;Q.G.mode='play';Q.G.dlg=null;Q.startGolf(0,1);T(3);if(step(!!Q.G.golf,'the practice hole opens again'+' (mode '+Q.G.mode+')')){Q.G.golf.ph='retry';Q.G.golf.t=60;K.KeyL=1;T(1);K.KeyL=0;T(2);step(Q.G.mode!=='golf'&&Q.S.beats.includes('practice'),'B skips the practice hole')}
fresh();go(18,23);for(const [n,b] of [[1,'first'],[9,'nine'],[18,'eighteen'],[27,'all']]){Q.S.shards=[];for(let i=1;i<=n;i++)Q.S.shards.push(Q.HD0+i);Q.storyBeat();T(2);step(Q.G.mode==='scene'&&Q.G.scene.name===b,'story beat at '+n+' pieces');for(let i=0;i<20&&Q.G.mode==='scene';i++){K.Enter=1;T(1);K.Enter=0;T(30)}adv();Q.G.mode='play'}
Q.storyBeat();T(2);step(Q.G.mode==='play','each beat plays once');
fresh();Q.S.shards=[];Q.enterDungeon(Q.NDUN);T(60);Q.G.mode='play';const tb=Q.G.dg.boss;tb.t=Q.dunTiles(tb);Q.setRoom(tb);Q.P.x=112;Q.P.y=124;Q.onEnter();Q.G.mode='play';T(3);step(Q.G.mode==='scene'&&Q.G.scene.name==='throne','the King speaks before the final fight');
fresh();go(18,23);Q.winGame();step(Q.G.mode==='scene'&&Q.G.scene.name==='ending','winning plays the ending');for(let i=0;i<20&&Q.G.mode==='scene';i++){K.Enter=1;T(1);K.Enter=0;T(30)}step(Q.G.mode==='win','the ending leads to the win screen');
fresh();go(18,23);Q.S.shards=[];for(let i=1;i<=18;i++)Q.S.shards.push(Q.HD0+i);step(Q.sceneEra()===2,'the land darkens after 18 pieces');
// admin save update (?admin=sync or the admin menu): retired items go, earned items under today's rules arrive, nothing earned is taken
{fresh();go(18,23);Q.S.items.bow=1;Q.S.sel='bow';Q.S.beats=['practice','first'];Q.S.lenny=0;Q.S.items.shield=0;Q.S.shards=[];for(let i=1;i<=18;i++)Q.S.shards.push(Q.HD0+i);
  const d1=Q.HD0+1;Q.S.dun[d1]=Object.assign(Q.S.dun[d1]||{},{item:1});const it=Q.DUN[d1].item;delete Q.S.items[it];delete Q.S.items.disc_mid;delete Q.S.items.disc_drive;Q.S.items.sponsor=0;Q.S.bombs=7;
  const r=Q.syncSave();step(!Q.S.items.bow&&Q.S.sel!=='bow','the bow is taken out of an old save');step(Q.S.items.disc_mid&&Q.S.items.disc_drive,'keepers\' discs for won holes arrive');
  step(!it||Q.S.items[it]||Q.S.items.chakram,'a hole item already taken is handed over as it works now');step(Q.S.lenny&&Q.S.items.bell&&Q.S.items.shield,'Lenny, his bell and the groundskeeper kit arrive');
  step(Q.S.items.sponsor&&Q.S.bombs>=7,'the sponsor at 18 pieces, and no bombs are lost');adv();const r2=Q.syncSave();step(!r2.add.length&&!r2.gone.length,'a second run changes nothing');adv();Q.G.mode='play'}
// admin menu is hidden without the flag
fresh();go(18,23);Q.openAdmin();step(Q.G.mode!=='admin','admin menu needs ?admin');
// tee boxes: walk on to drop in; holes go in order; later tees sit inside a ring that needs an earlier hole's item
{const at=n=>{fresh();const h=Q.HOLES[n-1],[x,y]=h.key.split(',').map(Number);go(x,y);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.banner=null;Q.G.ents=[];Q.G.npcs=[];return Q.G.tee};
 const e5=at(5);Q.S.shards=[1,2,3].map(i=>Q.HD0+i);if(step(!!e5,'hole 5 has a tee box')){onTee();T(5);step(!Q.G.holeEnter&&Q.G.room.kind==='over','hole 5 stays sealed until hole 4 is won')}
 const e5b=at(5);Q.S.shards=[1,2,3,4].map(i=>Q.HD0+i);if(e5b){onTee();step(!!Q.G.holeEnter&&Q.G.holeEnter.n===5,'with hole 4 won, the hole 5 tee opens the ground')}
 const e1=at(1);Q.S.shards=[Q.HD0+1];if(e1){onTee();T(3);step(Q.G.mode==='dialog'&&Q.G.dlg.opts&&Q.G.dlg.opts.length===3&&/won/.test(Q.G.dlg.pages.flat().join(' ')),'a won tee offers replay, the dungeon or leave');Q.G.mode='play';Q.G.dlg=null}
 const e9=at(9);step(e9&&e9.gate==='ember'&&[...Q.G.room.t].includes(Q.TH),'hole 9 tee sits inside thorns');if(e9){const c=e9.c*16+8,w=(e9.w-1)*16+8;Q.S.items.flame=1;Q.G.shots.push({kind:'pfire',from:'p',x:c,y:w+14,vx:0,vy:-3,r:3,life:30,dmg:1,hit:new Set()});for(let i=0;i<20;i++)T(1);step(![...Q.G.room.t].includes(Q.TH)&&Q.S.opened.includes('e:'+Q.HOLES[8].key),'a Flame Rod fireball burns the thorns')}
 const e12=at(12);step(e12&&e12.gate==='crystal'&&[...Q.G.room.t].includes(Q.EY),'hole 12 tee sits inside a crystal seal');
 const e20=at(20);step(e20&&e20.gate==='obsidian'&&[...Q.G.room.t].includes(Q.OS),'hole 20 tee sits inside obsidian');if(e20){const c=e20.c*16+8,w=(e20.w-1)*16+8;const fire=()=>{Q.G.shots.push({kind:'pfire',from:'p',x:c,y:w+14,vx:0,vy:-3,r:3,life:30,dmg:1,hit:new Set()});for(let i=0;i<20;i++)T(1)};
  fire();step([...Q.G.room.t].includes(Q.OS),'a plain Flame Rod cannot melt obsidian');Q.S.items.inferno=1;Q.G.gateHint=0;fire();step(![...Q.G.room.t].includes(Q.OS),'the Inferno melts it')}
 fresh();go(18,23);Q.G.mode='play';step(Q.teeNext()&&Q.teeNext().n===1,'the map points at hole 1 first');Q.S.shards=[1,2,3].map(i=>Q.HD0+i);step(Q.teeNext().n===4,'then at the first hole not yet won')}
// disc gates on moat islands: Ember burns thorns, Crystal wakes the eye; nothing else opens them, jumps can't clear them, they stay open
{const gs={ember:[],crystal:[]};for(let y=0;y<Q.WH;y++)for(let x=0;x<Q.WW;x++){const rm=Q.genScreen(x,y);if(rm.jf&&rm.jf.gate)gs[rm.jf.gate].push([x,y])}
 step(gs.ember.length>=3&&gs.crystal.length>=3,'the world has a few disc gates (ember '+gs.ember.length+', crystal '+gs.crystal.length+')');
 if(gs.ember.length){fresh();const [x,y]=gs.ember[0];const rm=go(x,y);const th=[...rm.t].indexOf(Q.TH);step(th>=0,'an ember gate has thorns');
  Q.gateHit({x:0,y:0,dk:'disc_mid'},Q.TH);step([...Q.G.room.t].includes(Q.TH),'a plain disc does not burn thorns');
  Q.P.z=8;step(!Q.freeP((th%16)*16,(th>>4)*16-6),'a jump cannot clear thorns');Q.P.z=0;
  Q.gateHit({x:0,y:0,dk:'disc_glow',glow:1},Q.TH);step(![...Q.G.room.t].includes(Q.TH)&&Q.S.opened.includes('e:'+x+','+y),'the Ember disc burns the thorns away');
  const again=go(x,y);step(![...again.t].includes(Q.TH),'burnt thorns stay gone')}
 if(gs.crystal.length){fresh();const [x,y]=gs.crystal[0];const rm=go(x,y);step([...rm.t].includes(Q.EY)&&[...rm.t].includes(Q.SG),'a crystal gate has a seal and an eye');
  Q.gateHit({x:0,y:0,dk:'disc_drive'},Q.EY);step([...Q.G.room.t].includes(Q.SG),'another disc does not wake the eye');
  Q.gateHit({x:0,y:0,dk:'disc_crystal'},Q.EY);step(![...Q.G.room.t].includes(Q.SG)&&![...Q.G.room.t].includes(Q.EY),'the Crystal disc opens the seal');
  const again=go(x,y);step(![...again.t].includes(Q.SG),'an opened seal stays open')}}
// biome courses: hole 1 is a short straight par 3; each course takes its biome's name and hazard
{const h1=Q.HOLES[0],c1=Q.golfCourse(h1);step(h1.par===3&&!c1.mid&&!c1.water.length&&c1.bk.x===128&&c1.wind.s<=0.02,'hole 1 is a straight par 3 with no water and little wind');
 const seen=new Set();for(const h of Q.HOLES)seen.add(Q.holeBiome(h));step(seen.size>=8,'holes span '+seen.size+' biome courses');
 const v=Q.HOLES.find(h=>Q.holeBiome(h)==='volcano');fresh();go(18,23);Q.startGolf(v.n);T(3);const g=Q.G.golf;if(step(!!g,'the volcano challenge opens'+' (mode '+Q.G.mode+')')){g.ph='aim';const w=g.c.water[0];
 if(w){g.disc={x:w.x+w.w/2,y:w.y+w.h/2,gd:Q.gDisc()};Q.golfEnd('stop');step(g.msg&&/LAVA/.test(g.msg.s),'volcano hazards are lava')}}
 Q.G.golf=null;Q.G.mode='play'}
// a keeper per hole: 27 different bosses (the Bog Hydra included); each new pattern fires and hands back to moving
{const names=Q.HOLES.map(h=>Q.DUN[Q.HD0+h.n].boss.n);step(new Set(names).size===27,'27 holes have 27 different bosses');step(names.includes('BOG HYDRA'),'the Bog Hydra has a hole');
 for(const pat of ['rain','wall','cross','burrow','sweep']){fresh();Q.enterDungeon(Q.HD0+27);T(60);Q.G.mode='play';const bb=Q.G.dg.boss;bb.t=Q.dunTiles(bb);Q.setRoom(bb);Q.P.x=112;Q.P.y=124;Q.onEnter();Q.G.mode='play';for(let i=0;i<400;i++){const b0=Q.G.ents.find(o=>o.boss);if(b0&&!b0.spawn&&Q.G.mode==='play')break;if(['dialog','hold'].includes(Q.G.mode))adv();T(1)}
  const e=Q.G.ents.find(o=>o.boss);if(!e){step(false,'boss spawned for '+pat);continue}Q.P.inv=9999;e.st=pat;e.pt=0;const n0=Q.G.shots.length;let shots=0,hitWhileUnder=null;
  for(let i=0;i<170&&e.st===pat;i++){T(1);shots=Math.max(shots,Q.G.shots.length-n0);if(pat==='burrow'&&e.pt===30)hitWhileUnder=Q.hitEnemy(e,1,e.x,e.y)}
  step(shots>0&&e.st==='move','the '+pat+' pattern fires and returns to moving');if(pat==='burrow')step(hitWhileUnder===false,'a burrowed boss cannot be hit');Q.P.inv=0}}
// sword levels you can feel: foes scale with crown pieces, not sword level; a perk every 5 levels
{fresh();go(18,23);const ty=Object.keys(Q.EN).find(k=>Q.EN[k].hp>=3)||Object.keys(Q.EN)[0];const hpAt=(L,n)=>{Q.S.swl=L;Q.S.shards=[];for(let i=1;i<=n;i++)Q.S.shards.push(Q.HD0+i);return Q.makeEnemy(ty,100,80,3).hp};
 step(hpAt(1,0)===hpAt(20,0),'foe health ignores sword level');step(hpAt(1,27)>hpAt(1,0)*2,'foe health grows with crown pieces');
 const hits=L=>{Q.S.swl=L;return Math.ceil(hpAt(L,9)/Q.swordDmg())};step(hits(20)<hits(1),'a level 20 sword kills in fewer hits ('+hits(1)+' -> '+hits(20)+')');
 Q.S.shards=[];Q.P.dir=1;Q.S.swl=4;const b4=Q.swordBox();Q.S.swl=5;const b5=Q.swordBox();step(b5.w>b4.w,'level 5 reaches further');
 Q.S.swl=9;Q.P.atk=5;Q.P.wep=null;press('KeyJ');const s9=Q.P.atk;Q.P.atk=0;T(20);Q.S.swl=10;Q.P.atk=5;Q.P.wep=null;press('KeyJ');step(s9<5&&Q.P.atk>=12,'level 10 chains the next swing early');Q.P.atk=0;T(20);
 Q.S.swl=15;Q.S.hp=2;Q.G.shots=[];Q.maybeBeam();const bm=Q.G.shots.find(s=>s.kind==='beam');step(!!bm&&bm.pierce>0,'level 15 fires a piercing beam at low health');Q.G.shots=[];Q.S.hp=Q.S.maxHp;
 Q.S.swl=29;const d29=Q.swordDmg();Q.S.swl=30;step(Q.swordDmg()-d29>1,'level 30 ember blade adds damage');
 Q.S.swl=25;Q.G.ents=[];const fe=Q.makeEnemy(ty,Q.P.x+20,Q.P.y,3);fe.hp=999;fe.maxhp=999;fe.spawn=0;Q.G.ents.push(fe);const dm=[];
 for(let k=0;k<3;k++){fe.inv=0;fe.kbT=0;fe.x=Q.P.x+16;fe.y=Q.P.y;const h0=fe.hp;Q.P.atk=10;Q.P.swing++;Q.P.wep=null;Q.swordHits();dm.push(h0-fe.hp);T(10)}
 step(dm[2]>=dm[0]*1.9&&dm[0]>0,'level 25: the third hit in a row hits double ('+dm.join(',')+')');Q.G.ents=[];
 for(let i=1;i<=14;i++)Q.S.shards.push(Q.HD0+i);Q.S.swl=4;Q.S.swx=Q.swNeed(4)-1;Q.G.banner=null;Q.swordXP(1);step(Q.S.swl===5&&Q.G.banner&&/REACH/.test(Q.G.banner.s),'a perk level shows a banner')}
// sword XP is for skill: only sword kills count, clean and spin kills earn more, a hit taken costs progress, a flawless boss pays double
{fresh();go(18,23);for(let i=1;i<=14;i++)Q.S.shards.push(Q.HD0+i);Q.S.swl=10;Q.G.ents=[];const ty=Object.keys(Q.EN)[0];const mk=()=>{const e=Q.makeEnemy(ty,Q.P.x+20,Q.P.y,1);e.spawn=0;Q.G.ents.push(e);return e};
 const gain=f=>{Q.S.swx=0;f();return Q.S.swx};
 step(gain(()=>{const e=mk();Q.G.lastSword=null;Q.killEnemy(e)})===0,'a kill that is not a sword blow earns no sword XP');
 Q.G.hurtT=Q.G.t;step(gain(()=>{const e=mk();Q.swordMark(e,'sword');Q.killEnemy(e)})===1,'a sword kill right after being hit earns 1');
 Q.G.hurtT=-1e9;step(gain(()=>{const e=mk();Q.swordMark(e,'sword');Q.killEnemy(e)})===2,'a clean sword kill earns 2');
 step(gain(()=>{const e=mk();Q.swordMark(e,'spin');Q.killEnemy(e)})===3,'a clean spin kill earns 3');
 Q.S.swx=5;Q.P.inv=0;Q.P.roll=0;Q.G.mode='play';Q.hurtPlayer(1,Q.P.x+20,Q.P.y);step(Q.S.swx===4,'a hit taken costs sword progress');Q.P.inv=0;
 Q.S.swx=0;Q.G.fightHurt=0;Q.bossXP();step(Q.S.swx===10,'a boss beaten without a hit pays 10');Q.S.swx=0;Q.G.fightHurt=2;Q.bossXP();step(Q.S.swx===5,'a boss beaten after hits pays 5');Q.G.ents=[]}
// recurring cast: meets you at an unwon tee once due; reply choices move rapport and advance the beat
{fresh();const setPc=n=>{Q.S.shards=[];for(let i=1;i<=n;i++)Q.S.shards.push(Q.HD0+i)};const at=n=>{const h=Q.HOLES[n-1],[x,y]=h.key.split(',').map(Number);go(x,y);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.banner=null;return Q.G.npcs.find(o=>o.cast)};
 setPc(0);step(!at(5),'no cast before the first crown piece');setPc(1);step(!at(1),'the cast never waits at a hole already won');
 const k=at(5);step(k&&k.cast==='goose','Goose waits at the next unwon tee after the first piece');
 if(k){Q.talkTo(k);toOpts();
  step(Q.G.mode==='dialog'&&Q.G.dlg.opts&&Q.G.dlg.opts.length===3,'Goose offers three replies');press('ArrowDown');step(Q.G.dlg&&Q.G.dlg.sel===1,'down moves the reply cursor');press('KeyJ');
  step(Q.G.mode==='dialog'&&/hole nine/i.test(Q.G.dlg.pages.flat().join(' ')),'Goose answers the reply you picked');adv();adv();
  step(Q.S.cast.goose.i===1&&Q.S.cast.goose.r===1&&!Q.G.npcs.some(o=>o.cast),'the reply sets rapport, the beat advances and Goose leaves');
  step(!at(5),'the next beat waits for more crown pieces')}
 setPc(3);const k2=at(5);step(k2&&k2.cast==='goose'&&/I wrote it down/.test(Q.CAST.goose.beats[1].say(Q.S.cast.goose.r)),'with rapport, Goose warms up');
 fresh();setPc(7);Q.S.cast={goose:{i:9,r:0},morrow:{i:9,r:0},rowan:{i:9,r:0}};Q.S.q.cat=1;step(!at(9),'Mittens waits until she is home with Granny');Q.S.q.cat=3;const m=at(9);step(m&&m.cast==='mittens','then Mittens comes to visit');
 fresh();Q.S.q.cat=3;setPc(18);Q.S.inv.p_heal=0;for(let b=0;b<3;b++){step(Q.beatTalk('granny'),'Granny has chat '+(b+1)+' after the cat quest');toOpts();press('KeyJ');adv();adv()}
 step(Q.S.inv.p_heal===1&&!Q.beatTalk('granny'),"Granny's soup arrives and her chats run out");Q.G.mode='play';Q.G.dlg=null}
// Goose's matches: offered after holes 9/18/27, she tees off first, lower total wins, ties and losses rematch, wins upgrade discs
{fresh();go(18,23);for(const k of ['disc_mid','disc_drive'])Q.S.items[k]=1;Q.G.mode='play';
 Q.rivalQueue(9);T(2);step(Q.G.mode==='dialog'&&Q.G.dlg.opts&&/Goose|GOOSE/.test(Q.G.dlg.pages.flat().join(' ')),'winning hole 9 brings Goose\'s challenge');toOpts();press('KeyJ');
 const g=Q.G.golf;step(g&&g.match&&g.match.idx===0&&!g.admin,'accepting starts the hole 9 match');
 if(g&&g.match){g.t=40;press('KeyJ');for(let i=0;i<600&&g.ph==='rival';i++)T(1);step(g.match.ks>=1&&g.ph==='aim','Goose tees off first, then it is Wren\'s turn');
  const m=g.match;m.kin=1;m.ks=4;g.strokes=2;Q.golfIn();for(let i=0;i<120&&g.ph!=='mres';i++)T(1);step(g.ph==='mres'&&m.res==='win','a lower total wins the match');
  const d0=Q.discStat('disc_drive').max;g.t=60;press('KeyJ');step(Q.S.upg.drive&&Q.discStat('disc_drive').max===d0+30&&Q.S.rival.won.includes(0)&&!Q.S.rival.pend.includes(0),'the win upgrades the Driver by 30 ft');adv()}
 Q.G.mode='play';Q.G.dlg=null;Q.startMatch(1);const g2=Q.G.golf;if(step(!!(g2&&g2.match),'the hole 18 match opens'+' (mode '+Q.G.mode+')')){g2.ph='aim';g2.match.kin=1;g2.match.ks=2;g2.strokes=3;Q.S.rival.pend=[1];Q.golfIn();for(let i=0;i<120&&g2.ph!=='mres';i++)T(1);
 step(g2.match.res==='lose','a higher total loses');g2.t=60;press('KeyL');adv();step(!Q.G.golf&&Q.S.rival.pend.includes(1)&&!Q.S.upg.wind,'B leaves the rematch for later, with no prize')}
 {const h=Q.HOLES[17],[x,y]=h.key.split(',').map(Number);go(x,y);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;step(Q.G.npcs.some(o=>o.rivalMatch===2),'Goose waits by the hole 18 basket for the rematch')}
 Q.G.mode='play';Q.startMatch(1);const g3=Q.G.golf;if(step(!!(g3&&g3.match),'the hole 18 rematch opens'+' (mode '+Q.G.mode+')')){g3.ph='aim';g3.match.kin=1;g3.match.ks=3;g3.strokes=3;Q.golfIn();for(let i=0;i<120&&g3.ph!=='mres';i++)T(1);step(g3.match.res==='tie','an equal total is a tie');
 g3.t=60;press('KeyJ');step(Q.G.golf&&Q.G.golf.match&&Q.G.golf.match.ks===0&&Q.G.golf.strokes===0,'A replays a tie straight away');
 const g4=Q.G.golf;if(g4&&g4.match){g4.ph='aim';g4.match.kin=0;g4.strokes=g4.c.par+3;g4.disc={x:g4.lie.x,y:g4.lie.y};Q.golfAfter();for(let i=0;i<600&&g4.ph!=='mres';i++)T(1);step(g4.ph==='mres'&&g4.match.res==='lose','par + 3 without holing out gives the match away')}}
 Q.G.golf=null;Q.G.mode='play'}
// medals and records: best score per hole, medals, replays from a won tee (no hearts at stake), all-birdie card bonus
{fresh();const h=Q.HOLES[3];Q.S.bk={};step(Q.recordScore(h,h.par)==='new'&&Q.medalOf(h)==='bronze','par is a bronze medal');
 step(Q.recordScore(h,h.par+1)===''&&Q.S.bk[h.key].s===h.par,'a worse score never replaces the best');step(Q.recordScore(h,h.par-1)==='best'&&Q.medalOf(h)==='silver','a birdie lifts it to silver');
 Q.recordScore(h,h.par-2);step(Q.medalOf(h)==='gold','an eagle is gold');const h2=Q.HOLES[1];Q.recordScore(h2,1);step(Q.medalOf(h2)==='gold','an ace is gold');
 fresh();go(18,23);Q.S.bk={};Q.S.shards=[Q.HD0+4];Q.recordScore(h,h.par);const mh=Q.S.maxHp;Q.startReplay(4);const g=Q.G.golf;step(g&&g.replay&&!g.admin,'a won hole can be replayed');
 if(g){g.ph='aim';for(let k=0;k<3;k++){g.strokes=g.c.par+3;Q.golfAfter();step(g.ph==='retry','over par on a replay asks to go again');Q.golfReset()}step(Q.S.maxHp===mh,'missing a replay three times costs no heart');
 g.strokes=g.c.par-1;g.made=1;g.ph='done';g.t=120;press('KeyJ');step(!Q.G.golf&&Q.S.bk[h.key].s===h.par-1&&Q.G.banner&&/SILVER/.test(Q.G.banner.s),'a better replay sets the best and shows the new medal')}
 Q.startReplay(4);if(step(!!Q.G.golf,'the replay opens again'+' (mode '+Q.G.mode+')')){Q.G.golf.ph='retry';Q.G.golf.t=60;press('KeyL');step(!Q.G.golf&&Q.G.mode==='play','B leaves a replay')}
 fresh();Q.S.bk={};Q.S.cardGold=[];Q.G.heartQ=null;for(const hh of Q.HOLES.slice(0,8))Q.recordScore(hh,hh.par-1);step(!Q.G.heartQ,'eight birdies are not a full card');Q.recordScore(Q.HOLES[8],Q.HOLES[8].par-1);
 step(Q.G.heartQ&&Q.S.cardGold.includes(1),'birdie or better on all nine holes of card 1 earns a heart container');Q.G.heartQ=null;Q.recordScore(Q.HOLES[0],1);step(!Q.G.heartQ,'the card bonus is paid once');
 fresh();Q.S.bk={};const h4=Q.HOLES[3],[x4,y4]=h4.key.split(',').map(Number);Q.S.shards=[Q.HD0+4];Q.recordScore(h4,h4.par);go(x4,y4);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.banner=null;Q.G.npcs=[];
 if(onTee()){T(3);toOpts();press('KeyJ');T(2);step(Q.G.mode==='dialog'&&Q.G.dlg.opts&&/Replay hole 4/.test(Q.G.dlg.pages.flat().join(' ')),'stepping on a won hole\'s tee offers a replay')}Q.G.mode='play';Q.G.dlg=null}
// landmarks: 60 (two per region + 12 Warden Stones), each fits and can be reached; fewer jump places; each payload works
{const L=Q.LMS,per={};for(const l of L)if(l.kind==='site')per[l.rn]=(per[l.rn]||0)+1;step(L.length===60&&L.filter(l=>l.kind==='warden').length===12,'60 landmarks, 12 of them Warden Stones');
 step(Q.CEN.every(r=>per[r[3]]===2),'two landmarks in every region');let fits=0,reach=0;for(const l of L){const [x,y]=l.key.split(',').map(Number),rm=Q.genScreen(x,y);if(rm.lm){fits++;const seen=Q.reachFromExits(rm.t);if(seen[rm.lm.fw2*16+rm.lm.fc])reach++}}
 step(fits===60&&reach===60,'every landmark fits and the spot in front of it can be reached ('+fits+'/'+reach+')');
 const J={hurdle:0,rune:0,moat:0};for(let y=0;y<Q.WH;y++)for(let x=0;x<Q.WW;x++){const rm=Q.genScreen(x,y);if(rm.jf)J[rm.jf.kind]++}step(J.hurdle<=14&&J.rune<=14&&J.moat<=20&&J.hurdle>=6&&J.rune>=6&&J.moat>=10,'jump places cut to about 10-15 each '+JSON.stringify(J));
 fresh();const pick=pay=>L.find(l=>l.pay===pay);const visit=l=>{const [x,y]=l.key.split(',').map(Number);go(x,y);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;return Q.G.npcs.find(n=>n.lm)};
 const v=pick('vista'),n0=Q.S.visited.length;const lv=visit(v);step(!!lv,'a landmark has a talk point');Q.G.banner=null;const nv=Q.S.visited.length;Q.lmTalk(v.id);adv();step(Q.S.visited.length>nv+10&&Q.S.lm.includes(v.id),'a vista fills in the map around it');
 const c=pick('chest'),g0=Q.S.gems,hp0=Q.S.hpc;visit(c);Q.lmTalk(c.id);adv();T(3);step(Q.S.gems>g0||Q.S.hpc!==hp0||Q.G.heartQ,'a chest landmark gives a reward');const g1=Q.S.gems;Q.lmTalk(c.id);adv();step(Q.S.gems===g1,'a chest pays out only once');
 const sh=pick('shrine');Q.S.hp=1;visit(sh);Q.lmTalk(sh.id);adv();step(Q.S.hp===Q.S.maxHp&&Q.G.bf.iron>0,'a shrine heals and blesses the blade');
 fresh();Q.G.heartQ=null;const ws=L.filter(l=>l.kind==='warden');ws.slice(0,11).forEach(w=>{Q.lmTalk(w.id);adv()});step(!Q.G.heartQ&&!Q.S.secrets.includes('wardens'),'eleven Warden Stones are not enough');
 const mhw=Q.S.maxHp;Q.lmTalk(ws[11].id);adv();T(5);adv();T(5);step((Q.G.heartQ||Q.S.maxHp===mhw+2)&&Q.S.secrets.includes('wardens'),'the twelfth Warden Stone gives a heart container and a secret');Q.G.heartQ=null;Q.G.mode='play';
 step(Q.progress().some(r=>r[0]==='LANDMARKS'&&r[1]==='12/60'),'the progress report counts landmarks');
 fresh();const nl=L[5],[x5,y5]=nl.key.split(',').map(Number);go(x5,y5);Q.G.banner=null;Q.placeExtras(Q.G.room);step(Q.G.banner&&Q.G.banner.s===nl.nm,'a new landmark shows its name')}
// dungeon rooms: one theme puzzle per hole dungeon, traps that never block the cross corridor, floor styles
{fresh();let one=0,match=0,quiet=0,corr=0,trapRooms=0,fls=new Set();for(const h of Q.HOLES){const d=Q.HD0+h.n;Q.S.dun[d]=Q.S.dun[d]||{unl:[],keys:[],item:0,hc:0,vis:[]};const dg=Q.genDungeon(d),pz=dg.list.filter(o=>o.puz);
   if(pz.length===1)one++;if(pz[0]&&pz[0].puz===Q.HOLE_PUZ[Q.holeBiome(h)])match++;if(pz[0]&&!pz[0].en.length)quiet++;
   for(const o of dg.list){fls.add(o.fl);if(!o.trap)continue;trapRooms++;const tt=Q.dunTiles(o);let ok=true;for(let i=0;i<176;i++){const c=i%16,w=i>>4;if((c===7||c===8||w===5)&&(tt[i]===Q.SPK||tt[i]===Q.CF))ok=false}if(ok)corr++}}
 step(one===27&&match===27&&quiet===27,'every hole dungeon has one puzzle room, of its biome\'s kind, with no foes');step(trapRooms>=20&&corr===trapRooms,'traps ('+trapRooms+' rooms) never touch the cross corridor');step(fls.size===4,'rooms use all four floor styles');
 // spikes hurt only while up
 const hs=Q.HOLES.find(h=>{const dg=Q.genDungeon(Q.HD0+h.n);return dg.list.some(o=>o.trap==='spikes')}),ds=Q.HD0+hs.n;Q.enterDungeon(ds);T(60);adv();Q.G.mode='play';const so=Q.G.dg.list.find(o=>o.trap==='spikes');so.t=Q.dunTiles(so);Q.setRoom(so);Q.G.ents=[];Q.G.mode='play';
 const si=[...Q.G.room.t].indexOf(Q.SPK),sc=si%16,sw=si>>4;Q.P.x=sc*16;Q.P.y=sw*16-4;Q.P.inv=0;Q.S.hp=Q.S.maxHp;// wait for the middle of the down phase (not its last frames, which roll straight into the rise)
 let tt0=0;const ph=()=>(Q.G.t+sc*11)%96;while((ph()<32||ph()>80)&&tt0++<200)T(1);const h0=Q.S.hp;Q.P.x=sc*16;Q.P.y=sw*16-4;T(2);step(Q.S.hp===h0,'lowered spikes are safe');
 let tt1=0;while(!Q.spikeUp(sc)&&tt1++<200){Q.P.x=sc*16;Q.P.y=sw*16-4;T(1)}Q.P.inv=0;Q.P.x=sc*16;Q.P.y=sw*16-4;T(2);step(Q.S.hp<h0,'raised spikes hurt');
 // crumbling floor gives way and drops Wren back to safe ground
 const hc=Q.HOLES.find(h=>Q.genDungeon(Q.HD0+h.n).list.some(o=>o.trap==='crumble'));Q.enterDungeon(Q.HD0+hc.n);T(60);adv();Q.G.mode='play';const co=Q.G.dg.list.find(o=>o.trap==='crumble');co.t=Q.dunTiles(co);Q.setRoom(co);Q.G.ents=[];Q.G.mode='play';
 const ci=[...Q.G.room.t].indexOf(Q.CF),cc=ci%16,cw=ci>>4;Q.P.safe=[112,124];Q.P.inv=0;for(let i=0;i<40&&Q.G.room.t[ci]===Q.CF;i++){Q.P.x=cc*16;Q.P.y=cw*16-4;T(1)}step(Q.G.room.t[ci]===Q.PT&&Math.abs(Q.P.x-112)<20,'cracked floor gives way and drops Wren back')
 // a fall from crumbling floor never lands Wren inside anything, and a wedged Wren steps out on his own
 {Q.enterDungeon(Q.HD0+hc.n);T(60);adv();Q.G.mode='play';const co2=Q.G.dg.list.find(o=>o.trap==='crumble');co2.t=Q.dunTiles(co2);Q.setRoom(co2);Q.G.ents=[];Q.G.mode='play';
  let tile=-1;for(let i=0;i<176;i++){const c=i%16,w=i>>4;if(Q.G.room.t[i]===Q.CF&&Q.G.room.t[i-1]===Q.DF)tile=i}
  if(step(tile>=0,'found cracked floor beside plain floor')){const c=tile%16,w=tile>>4;Q.P.x=(c-1)*16+3;Q.P.y=w*16-4;Q.P.inv=0;T(2);const sf=Q.P.safe.slice();
   for(let i=0;i<40&&Q.G.room.t[tile]===Q.CF;i++){Q.P.x=c*16;Q.P.y=w*16-4;T(1)}T(2);step(Q.G.room.t[tile]===Q.PT&&Q.freeP(Q.P.x,Q.P.y),'a crumbled tile becomes a pit and Wren lands clear of it')}
  const bi=[...Q.G.room.t].findIndex((v,i)=>v===Q.BL&&i%16>1&&i%16<14&&(i>>4)>1&&(i>>4)<9);if(bi>=0){Q.P.x=(bi%16)*16;Q.P.y=(bi>>4)*16-6;Q.P.kbT=0;Q.P.roll=0;T(30);step(Q.freeP(Q.P.x,Q.P.y),'Wren wedged inside a block steps out on his own')}}
// the plates puzzle and its chest
 const hp=Q.HOLES.find(h=>Q.HOLE_PUZ[Q.holeBiome(h)]==='plates'&&h.n>14)||Q.HOLES.find(h=>Q.HOLE_PUZ[Q.holeBiome(h)]==='plates');fresh();Q.enterDungeon(Q.HD0+hp.n);T(60);adv();Q.G.mode='play';const po=Q.G.dg.list.find(o=>o.puz);po.t=Q.dunTiles(po);Q.setRoom(po);Q.onEnter();Q.G.ents=[];Q.G.mode='play';Q.G.dlg=null;
 step(Q.G.puz&&Q.G.puz.type==='plates','the plates puzzle starts');for(const [c,w] of Q.PLPOS){Q.P.x=c*16;Q.P.y=w*16-4;T(2)}step(Q.G.puz.done&&Q.S.dun[Q.HD0+hp.n].hps===1,'stepping on all four plates in time solves it');
 const ch=Q.G.picks.find(p=>p.content==='hpuz');step(!!ch,'solving it brings out the puzzle chest');if(ch){const g0=Q.S.gems,hp0=Q.S.hpc,mh0=Q.S.maxHp;Q.openChest(ch);adv();T(3);adv();step(hp.n>14?(Q.S.hpc!==hp0||Q.S.maxHp>mh0):Q.S.gems===g0+50,'the chest pays '+(hp.n>14?'a heart piece':'50 gems'));
   Q.setRoom(po);Q.onEnter();Q.G.mode='play';step(!Q.G.picks.some(p=>p.content==='hpuz')&&!Q.G.puz,'a solved puzzle room stays solved and its chest stays opened')}}
// a random duel cannot start while the ground is opening; the drop still happens
fresh();{const h3=Q.HOLES[2],[x3,y3]=h3.key.split(',').map(Number);go(x3,y3);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.banner=null;
 Q.S.shards=[Q.HD0+1,Q.HD0+2];if(onTee()){T(20);Q.G.duelPending='duelist';T(10);step(Q.G.mode!=='duel'&&!Q.G.duel,'no random duel while the ground opens');waitDun();step(Q.G.room.kind==='dun'&&Q.G.dn===Q.HD0+3,'the drop still happens (mode '+Q.G.mode+', room '+Q.G.room.kind+', he '+JSON.stringify(Q.G.holeEnter)+', duel '+!!Q.G.duel+', dlg '+(Q.G.dlg&&Q.G.dlg.pages&&Q.G.dlg.pages[0]||'').slice(0,60)+')')}}
// ambush: duel mid-ambush restores the ambush and clearing opens the gates
fresh();const ak=[...Q.ARENA][0].split(',').map(Number);go(ak[0],ak[1]);Q.P.x=112;Q.P.y=80;Q.onEnter();Q.G.mode='play';T(60);
Q.startDuel('duelist',{lvl:1});T(115);Q.G.duel.phase='ko';Q.G.duel.t=200;T(3);step(!!Q.G.arena,'ambush survives a duel');
for(let w=0;w<8&&Q.G.arena;w++){for(const e of Q.G.ents)if(!e.dead){e.inv=0;e.spawn=0;Q.hitEnemy(e,999,e.x,e.y)}T(120)}step(!Q.G.arena&&![...Q.G.room.t].includes(17),'clearing the ambush opens the gates');
// sword levels and heart pieces
fresh();const setPc=n=>{Q.S.shards=[];for(let i=1;i<=n;i++)Q.S.shards.push(Q.HD0+i)};
Q.swordXP(5000);step(Q.S.swl===Q.TUNE.sword.capBase,'with no crown pieces the sword stops at level '+Q.TUNE.sword.capBase);
setPc(7);Q.swordXP(5000);step(Q.S.swl>=15&&Q.S.swl<=19,'with 7 pieces it stops in the high teens ('+Q.S.swl+')');
setPc(13);Q.swordXP(5000);step(Q.S.swl<30,'one piece short of half the course, level 30 is still out of reach');
setPc(14);Q.swordXP(5000);step(Q.S.swl===30,'at 14 pieces (about half the course) the sword reaches level 30');const mh2=Q.S.maxHp;Q.S.hpc=0;for(let i=0;i<4;i++)Q.heartPiece('t');Q.G.mode='play';T(2);adv();step(Q.S.maxHp===mh2+2,'four heart pieces make a container');
// a keeper's death bursts without shaking the screen
fresh();Q.enterDungeon(Q.HD0+2);T(60);adv();Q.G.mode='play';{const bb=Q.G.dg.boss;bb.t=Q.dunTiles(bb);Q.setRoom(bb);Q.P.x=112;Q.P.y=124;Q.onEnter();Q.G.mode='play';T(200);const bs=Q.G.ents.find(e=>e.boss);
 if(step(!!bs,'the hole 2 keeper is in its room')){bs.inv=0;Q.hitEnemy(bs,99999,bs.x,bs.y);for(let i=0;i<10&&!Q.G.bossDie;i++)T(1);step(!!Q.G.bossDie,'the keeper falls');let mx=0;for(let i=0;i<90&&Q.G.bossDie;i++){T(1);mx=Math.max(mx,Q.G.shake)}step(mx===0,'a keeper dies with no screen shake (max '+mx+')')}Q.G.bossDie=null;Q.G.mode='play';Q.G.dlg=null}
// Link: a rare passer-by who is too busy to talk
fresh();go(18,23);Q.P.x=112;Q.P.y=80;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.npcs=Q.G.npcs.filter(o=>!o.wand);{const w0=Q.FOLK_KIND.map(k=>k[1]);Q.FOLK_KIND.forEach(k=>k[1]=k[0]==='busy'?1:0);for(let i=0;i<5&&!Q.G.npcs.some(o=>o.kind==='busy');i++)Q.spawnFolk(Q.G.room,[]);Q.FOLK_KIND.forEach((k,i)=>k[1]=w0[i]);const ln=Q.G.npcs.find(o=>o.kind==='busy');
 if(step(ln&&ln.name==='Link','Link can turn up among the folk')){let mv=0;for(let i=0;i<30;i++){const x0=ln.x,y0=ln.y;T(1);mv+=Math.hypot(ln.x-x0,ln.y-y0)}step(mv>6,'Link is always hurrying somewhere ('+mv.toFixed(0)+' px in 30 frames)');Q.folkTalk(ln);T(2);step(Q.G.mode==='dialog'&&/Hyrule/.test(Q.G.dlg.pages.flat().join(' ')),'Link is too busy to talk: Hyrule needs saving');adv();Q.G.mode='play'}}
// quick bar: tap Q/E switches, holding freezes the world, arrows scroll, letting go equips
fresh();go(18,23);Q.P.x=112;Q.P.y=80;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.ents=[];for(const k of ['boomerang','knives','axe','hammer','spear'])Q.S.items[k]=1;{const own=Q.usable(),s0=own[1];Q.S.sel=s0;
 press('KeyE');step(Q.S.sel===own[2]&&Q.G.mode==='play','tapping E switches to the next item');Q.S.sel=s0;
 K.KeyE=1;T(Q.TUNE.qbar.hold+2);step(Q.G.mode==='qbar'&&Q.S.sel===s0,'holding E opens the quick bar on the item you had');const t0=Q.S.time,px0=Q.P.x;
 press('ArrowRight');press('ArrowRight');step(Q.S.sel===own[3]&&Q.S.time===t0&&Q.P.x===px0,'arrows scroll the bar while the world stays frozen');
 press('ArrowLeft');K.KeyE=0;T(2);step(Q.G.mode==='play'&&Q.S.sel===own[2],'letting go of E equips the item under the cursor')
 for(const k of ['chakram','knives','thunder','flame','frost','fan','lantern','pick','silk'])Q.S.items[k]=1;const all=Q.usable();Q.S.sel=all[0];K.KeyE=1;T(Q.TUNE.qbar.hold+2);Q.S.sel=all[0];
 K.ArrowRight=1;T(Q.TUNE.qbar.delay+Q.TUNE.qbar.repeat*4);K.ArrowRight=0;T(1);const at=all.indexOf(Q.S.sel);step(at>=4&&at<=6,'holding an arrow repeats quickly ('+at+' steps)');
 Q.S.sel=all[all.length-1];step(Q.qbWin(all)===all.length-Q.TUNE.qbar.slots,'the row scrolls to keep the last item in view');K.KeyE=0;T(2)}
// dungeon foes climb with the hole number; goo is small; finished holes and caverns are marked
step(Q.DUN[Q.HD0+1].lvl===1&&Q.DUN[Q.HD0+27].lvl===10&&Q.HOLES.every(h=>h.n===1||Q.DUN[Q.HD0+h.n].lvl>=Q.DUN[Q.HD0+h.n-1].lvl),'dungeon foe level climbs from 1 at hole 1 to 10 at hole 27');
{fresh();const a=Q.makeEnemy('skeleton',0,0,Q.DUN[Q.HD0+1].lvl),b=Q.makeEnemy('skeleton',0,0,Q.DUN[Q.HD0+27].lvl);step(b.hp>a.hp*1.8&&b.tier===2&&a.tier===0,'a hole 27 skeleton is much tougher than a hole 1 one ('+a.hp+' vs '+b.hp+')')}
fresh();go(18,23);Q.G.slicks=[];Q.gooAt(100,100,1);step(Q.G.slicks[0].r<=8,'a big goo slick is small now (r '+Q.G.slicks[0].r+')');
{fresh();const h=Q.HOLES[0],d=Q.HD0+1;Q.S.shards=[d];Q.S.dun[d]={unl:[],keys:[],item:0,boss:1,hc:0,vis:[]};step(!Q.holeDone(1),'a won hole with treasure left is not done');Q.S.dun[d].item=1;Q.S.dun[d].hc=1;step(!Q.holeDone(1),'the puzzle chest is a secret too');Q.S.dun[d].hpc=1;step(Q.holeDone(1),'won with its item, heart and puzzle chest taken, the hole is done');step(Q.holeSecrets(2).some(q=>q[0]==='EYE'),'from hole 2 the curve-room chest counts')}
// the swing (NES style): A starts, A sets power, A on the release mark; past the line is a foot fault (+1); early pulls, late pushes; never pressing is a shank
{fresh();go(18,23);Q.startGolf(5);T(3);const g=Q.G.golf;if(step(!!g,'the hole 5 challenge opens for the swing check')){const W=Q.TUNE.golf.swing;
  const aim=()=>{g.ph='aim';g.t=200;g.msg=null;g.lie={x:g.c.tee.x,y:g.c.tee.y};g.lk='tee';g.mk={x:g.lie.x,y:g.lie.y-60};g.pv=null},swing=(pw,rel)=>{aim();press('KeyJ');T(6);g.sw.n=pw;press('KeyJ');T(1);g.sw.n=rel;press('KeyJ')};
  aim();press('KeyJ');step(g.ph==='swing'&&g.sw.st==='up','A in aim starts the swing');press('KeyL');step(g.ph==='aim','B backs out before power is set');
  let s0=g.strokes;swing(0.98,0.005);step(g.ph==='fly'&&g.strokes===s0&&/CLEAN/.test(g.msg.s),'power by the white line and A on the mark is clean ('+(g.msg&&g.msg.s)+')');
  s0=g.strokes;swing(W.line+0.02,0.005);step(g.strokes===s0+1&&/FOOT FAULT/.test(g.msg.s),'past the line is a foot fault: +1');
  swing(0.9,0.15);step(/PULLED LEFT/.test(g.msg.s),'early pulls left');swing(0.9,-0.12);step(/PUSHED RIGHT/.test(g.msg.s),'late pushes right');
  aim();s0=g.strokes;press('KeyJ');for(let i=0;i<500&&g.ph==='swing';i++)T(1);step(g.ph==='fly'&&g.strokes===s0+1,'never pressing: the meter maxes out past the line and the release is a shank');
  {aim();const D0=Q.golfAim().D;press('KeyJ');T(6);g.sw.n=W.rip+0.05;press('KeyJ');T(1);g.sw.n=0.005;press('KeyJ');step(g.disc&&g.disc.D>D0*1.03,'the rip zone throws past the marker')}
  step(W.speed+27*W.perHole>W.speed*1.4,'the needle is faster on later holes')}Q.G.golf=null;Q.G.mode='play'}
// the par rule: the hole is played out; par or better wins; holing out over par replays; at par+3 you pick up
{fresh();go(18,23);Q.startGolf(5);T(3);const g=Q.G.golf;if(g){g.ph='aim';g.strokes=g.c.par;g.lie={x:g.c.bk.x,y:g.c.bk.y+80};g.disc={x:g.lie.x,y:g.lie.y};Q.golfAfter();step(g.ph==='aim','reaching par without holing out plays on');
  g.strokes=g.c.par+1;Q.golfIn();g.t=120;press('KeyJ');step(g.ph==='retry'&&/BOGEY/.test(g.why),'holing out over par is a bogey: try again');
  Q.golfReset();g.strokes=g.c.par+Q.TUNE.golf.pickUp;Q.golfAfter();step(g.ph==='retry'&&g.why==='PICKED UP','at par+3 you pick up')}Q.G.golf=null;Q.G.mode='play'}
// hole design: fairway and rough, OB, gaps, chutes, guards, islands, mandos; penalties drop where the disc left play
{const cs=Q.HOLES.map(h=>Q.golfCourse(h)),has=t=>cs.filter(c=>c.tags.some(x=>x.startsWith(t))).length,flat=c=>Object.assign({},c,{trees:[],water:[],ob:[],mando:null,wind:{x:0,y:0,s:0,a:0},gust:0});
  step(has('OB')>=5&&has('GAP')>=4&&has('CHUTE')>=4&&has('GUARDED')>=4&&has('ISLAND')+has('PENINSULA')>=2&&has('MANDO')>=2,'the course has OB, gaps, chutes, guards, islands and mandos ('+['OB','GAP','CHUTE','GUARDED','ISLAND','PENINSULA','MANDO'].map(t=>t+' '+has(t)).join(', ')+')');
  step(cs[0].tags.length===0&&!cs[0].ob.length&&!cs[0].mando,'hole 1 stays plain');
  step(cs.every(c=>Q.golfTags(c).every(l=>l.length<=30)),'every hole card line fits');
  const ci=cs.find(c=>c.water.some(w=>w.ring)),ring=ci&&ci.water.find(w=>w.ring);if(step(!!ring,'there is an island or peninsula green')){step(Q.golfWet(ci,ring.x,ring.y-(ring.ri+ring.ro)/2)||Q.golfWet(ci,ring.x-(ring.ri+ring.ro)/2,ring.y),'the ring round the island is water');step(!Q.golfWet(ci,ring.x,ring.y),'the island itself is dry');const f=Q.lieFix(ci,ring.x+(ring.ri+3),ring.y);step(!Q.golfWet(ci,f.x,f.y),'a lie never ends in the ring')}
  const cm=cs.find(c=>c.mando);if(step(!!cm,'a hole has a mando')){const m=cm.mando,c2=Object.assign(flat(cm),{mando:m});
    const wrong=Q.golfSim(c2,{x:m.x-m.side*24,y:m.y+40},-Math.PI/2,90,0,{wind:0}),right=Q.golfSim(c2,{x:m.x+m.side*24,y:m.y+40},-Math.PI/2,90,0,{wind:0});step(wrong.kind==='mando'&&right.kind==='lie','passing a mando on the wrong side is a penalty, the right side is fine')}
  const c3=flat(cs[4]),st={x:128,y:c3.L-30};c3.path=[st,{x:128,y:20}];c3.fw=30;const sk=Q.golfSim(c3,st,-Math.PI/2,150,0,{wind:0}),pe=Q.golfPath(st.x,st.y,-Math.PI/2,150,0);step(st.y-sk.y>st.y-pe.y+150*0.06,'a disc skids on after landing on the fairway');
  const an=Q.golfSim(c3,st,-Math.PI/2,150,0.6,{wind:0}),hy=Q.golfSim(c3,st,-Math.PI/2,150,-0.6,{wind:0}),skid=(r,cv)=>{const e=Q.golfPath(st.x,st.y,-Math.PI/2,150,cv);return Math.hypot(r.x-e.x,r.y-e.y)};step(skid(an,0.6)>skid(hy,-0.6)*1.8,'an anhyzer skids farther than a hyzer');
  fresh();go(18,23);const hn=cs.findIndex(c=>c.ob.length)+1;Q.startGolf(hn);T(3);const g=Q.G.golf;if(g){const c=g.c;g.ph='aim';g.strokes=0;let ob=null;for(let y=c.L-70;y>50&&!ob;y-=8)for(let x=8;x<248;x+=6)if(Q.golfOB(c,x,y)&&!Q.golfWet(c,x,y)&&!c.trees.some(t=>Math.hypot(t.x-x,t.y-y)<12)){ob={x,y};break}
    g.disc={x:ob.x,y:ob.y,a:0,D:0,last:{x:c.tee.x,y:c.tee.y-30},gd:Q.gDisc()};Q.golfEnd('stop');step(g.strokes===2&&!Q.golfOB(c,g.lie.x,g.lie.y)&&/OUT OF BOUNDS/.test(g.msg.s),'out of bounds: +1 and a drop back in bounds');
    g.lk='rough';const m0=Q.discStat(g.bag[g.di]).max;step(Q.gDisc().max===Math.round(m0*(g.c.rangeK||1)*Q.TUNE.golf.hole.rough),'the rough cuts the range');g.lk='fair'}Q.G.golf=null;Q.G.mode='play'}
// putting: the slope asks for more uphill; long misses roll away downhill; Lenny reads it
{fresh();go(18,23);Q.startGolf(12);T(3);const g=Q.G.golf;if(g){const c=g.c;c.gr={a:Math.PI/2,s:1};c.wind={x:0.1,y:0,s:0.1,a:0};g.lie={x:c.bk.x,y:c.bk.y+25};Q.startPutt();const p=g.pt;
  step(p.elev>0&&p.E>p.d,'from below the basket the putt is uphill and needs more ('+p.elev.toFixed(1)+' ft up)');step(p.drift>0&&p.ideal<0,'a wind from the left drifts the putt right; aim left');
  p.aim=p.ideal;p.pw=p.E-3;Q.puttResolve();step(!p.made&&/SHORT/.test(p.res),'short is short');
  p.made=0;p.res='';p.land=null;p.spit=0;p.aim=p.ideal;p.pw=p.E+p.lw+6;Q.puttResolve();step(!p.made&&/PAST/.test(p.res)&&p.land&&p.land.y>c.bk.y+3,'too hard flies past and rolls away downhill');
  p.made=0;p.aim=p.ideal+p.tol+1;p.pw=p.E;Q.puttResolve();step(!p.made&&/RIGHT/.test(p.res),'aimed too far right misses right');
  g.lie={x:c.bk.x,y:c.bk.y+2};Q.startPutt();step(g.pt.ph==='tap','from 2 ft it is a tap-in');
  Q.S.lenny=1;Q.S.lennyOff=0;g.lie={x:c.bk.x,y:c.bk.y+25};g.msg=null;Q.startPutt();step(g.msg&&/LENNY: AIM/.test(g.msg.s),'Lenny reads the putt when he is with you');Q.S.lenny=0}Q.G.golf=null;Q.G.mode='play'}
// Lenny the caddie: joins after the first piece, follows, fetches a dropped disc, points to the next hole, reads the wind
{fresh();Q.S.lenny=0;go(18,23);Q.G.mode='play';Q.S.shards=[Q.HD0+1];Q.playScene('first');for(let i=0;i<20&&Q.G.mode==='scene';i++){K.Enter=1;T(1);K.Enter=0;T(30)}
 step(Q.S.lenny===1&&Q.G.mode==='dialog'&&/LENNY/.test(Q.G.dlg.pages.flat().join(' ')),'Lenny joins after the first crown piece');adv();adv();Q.G.mode='play';Q.G.dlg=null;
 Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.ents=[];const ln=Q.G.npcs.find(o=>o.lenny);if(step(!!ln,'Lenny is on the screen with Wren')){ln.x=20;ln.y=20;T(120);step(Math.hypot(ln.x-Q.P.x,ln.y-Q.P.y)<40,'Lenny follows Wren');
  Q.G.picks.push({kind:'discdrop',dk:'disc_putt',x:60,y:120,perm:1,rt:9999});Q.G.discOut=1;for(let i=0;i<400&&Q.G.picks.some(p=>p.kind==='discdrop');i++)T(1);step(!Q.G.picks.some(p=>p.kind==='discdrop')&&!Q.G.discOut,'Lenny fetches a dropped disc');
  Q.talkTo(ln);step(Q.G.mode==='dialog'&&/hole 2/.test(Q.G.dlg.pages.flat().join(' '))&&/(north|south|east|west)/.test(Q.G.dlg.pages.flat().join(' ')),'talking to Lenny points to the next hole');adv();adv();Q.G.mode='play';Q.G.dlg=null}
 Q.startGolf(5);T(3);const g=Q.G.golf;if(g){g.ph='aim';g.msg=null;g.lennyAt=null;g.c.wind.s=0.05;T(2);step(g.msg&&/LENNY/.test(g.msg.s),'Lenny reads the wind at a new lie')}Q.G.golf=null;Q.G.mode='play';Q.S.lenny=0}
// course weather: hole 1 is clear; later holes get their biome's weather; rain cuts range, gusts swing the wind
{const ws=Q.HOLES.map(h=>Q.golfCourse(h).weather);step(ws[0]==='clear'&&ws.filter(w=>w!=='clear').length>=8,'hole 1 is clear and the course has weather ('+ws.filter(w=>w!=='clear').length+' holes)');
 step(ws.slice(18).filter(w=>w!=='clear').length>ws.slice(0,9).filter(w=>w!=='clear').length,'the back nine has more weather than the front');
 fresh();go(18,23);Q.S.items.disc_drive=1;Q.startGolf(27);T(3);const g=Q.G.golf;if(g){const m0=Q.discStat('disc_drive').max;g.di=g.bag.indexOf('disc_drive');g.c.rangeK=0.92;step(Q.gDisc().max===Math.round(m0*0.92),'rain cuts a disc\'s range');g.c.gust=0.7;g.c.gph=0;step(Q.gustK(g.c,17)>1.5&&Q.gustK(g.c,52)<0.5,'gusts swing the wind up and down')}Q.G.golf=null;Q.G.mode='play'}
// disc collection: caverns and champions give rare discs; their flights do what they say; the rack page shows them
{fresh();go(18,23);const ck=Object.keys(Q.TUNE.golf.rareCav)[0],dk=Q.TUNE.golf.rareCav[ck];Q.S.items[dk]=0;Q.cavReward({content:'geode',cav:+ck});step(Q.S.items[dk]===1,'cavern '+ck+' gives the '+dk+' disc with its treasure');Q.G.mode='play';Q.G.dlg=null;
 Q.S.champs=0;Q.S.items.rd_anvil=0;Q.startDuel('duelist',{lvl:1});T(115);Q.G.duel.phase='ko';Q.G.duel.t=200;T(3);step(Q.S.items.rd_anvil===1,'the first champion win gives the Anvil');Q.G.mode='play';Q.G.dlg=null;
 step(Q.RDISCS.length===6&&Q.RDISCS.every(k=>Object.values(Q.TUNE.golf.rareCav).includes(k)||Object.values(Q.TUNE.golf.rareChamp).includes(k)),'all six rare discs have a home');
 Q.S.items.rd_root=1;Q.S.items.rd_skipper=1;Q.startGolf(27);T(3);const g=Q.G.golf;if(g){g.ph='aim';g.bag=Q.golfBag();step(g.bag.includes('rd_root')&&g.bag.includes('rd_skipper'),'rare discs go in the golf bag');
  g.c.trees=[{x:g.lie.x,y:g.lie.y-40,r:8}];g.di=g.bag.indexOf('rd_root');g.disc={x:g.lie.x,y:g.lie.y,a:-Math.PI/2,v:3,v0:3,cv:0,t:0,T:60,zm:6,z:0,hitB:0,gd:Q.gDisc()};g.ph='fly';for(let i=0;i<40&&g.ph==='fly';i++)Q.golfFly();step(g.disc.passT>0&&g.disc.y<g.lie.y-50,'the Rootseeker slips through a tree');
  g.c.water=[{x:g.lie.x-20,y:g.lie.y-80,w:40,h:20}];g.c.trees=[];g.strokes=0;g.di=g.bag.indexOf('rd_skipper');g.disc={x:g.lie.x,y:g.lie.y-70,a:-Math.PI/2,v:0,v0:3,cv:0,t:0,T:60,zm:6,z:0,hitB:0,gd:Q.gDisc()};Q.golfEnd('stop');step(g.strokes===1&&g.msg&&/SKIP/.test(g.msg.s),'the Skipper skips off water with no penalty')}
 Q.G.golf=null;Q.G.mode='pause';Q.G.ppage=0;press('KeyE');press('KeyE');step(Q.G.ppage===2,'E twice reaches the disc rack');Q.G.mode='play'}
// Night Round: from the win screen, A starts it: gear kept, crown and dungeons reset, mirrored courses, tougher keepers, and the King's match at the end
{fresh();go(18,23);Q.S.items.disc_drive=1;Q.S.shards=Q.HOLES.map(h=>Q.HD0+h.n);Q.S.swl=20;const mh=Q.S.maxHp;Q.G.mode='win';Q.G.winT=200;press('KeyJ');T(2);
 step(Q.S.ng===1&&Q.S.shards.length===0&&Q.S.items.disc_drive===1&&Q.S.swl===20&&Q.S.maxHp===mh,'A on the win screen starts the Night Round, keeping gear');
 step(Q.G.mode==='scene'&&Q.G.scene.name==='night','the Night Round opens with its scene');for(let i=0;i<20&&Q.G.mode==='scene';i++){K.Enter=1;T(1);K.Enter=0;T(30)}Q.G.mode='play';Q.G.dlg=null;
 const h5=Q.HOLES[4],c=Q.golfCourse(h5);Q.S.ng=0;const c0=Q.golfCourse(h5);Q.S.ng=1;step(Math.abs(c.bk.x-(256-c0.bk.x))<0.01&&Math.abs(c.tee.x-(256-c0.tee.x))<0.01,'courses are mirrored by night');
 step(Q.dlvlS(Q.HD0+5)===Q.DUN[Q.HD0+5].lvl+4&&Q.nightK()===1.5,'night foes are 4 levels up and keepers have 50% more hp');
 Q.startMatch(3);const g=Q.G.golf;if(step(g&&g.match&&g.h.n===27,'the King\'s match is on hole 27')){g.ph='mres';g.t=60;g.match.res='lose';press('KeyL');step(Q.G.golf&&Q.G.golf.match,'B cannot walk away from the King');g.t=60;press('KeyJ');step(Q.G.golf&&Q.G.golf.match&&Q.G.golf.match.ks===0,'A replays him');
  const g2=Q.G.golf;g2.ph='mres';g2.t=60;g2.match.res='win';press('KeyJ');adv();T(3);step(Q.S.won===1&&Q.G.mode==='scene'&&Q.G.scene.name==='ending','beating the King honestly ends the Night Round')}Q.G.golf=null;Q.G.mode='play';Q.G.scene=null;Q.S.ng=0}
// the Caddie Bell puts Lenny away and calls him back; he trails far enough behind that A in front of Wren misses him
{fresh();go(18,23);Q.P.x=112;Q.P.y=100;Q.lennyJoin();adv();adv();adv();Q.G.mode='play';Q.G.dlg=null;Q.onEnter();Q.G.mode='play';Q.G.ents=[];
 step(Q.S.items.bell===1&&Q.usable().includes('bell'),'Lenny hands over the Caddie Bell');Q.S.sel='bell';
 const ln0=Q.G.npcs.find(o=>o.lenny);if(ln0){Q.P.dir=1;for(let i=0;i<120;i++)T(1);const tb=Q.talkBox?Q.talkBox():null;step(Math.hypot(ln0.x-Q.P.x,ln0.y-Q.P.y)>=18,'Lenny walks a few steps behind ('+Math.round(Math.hypot(ln0.x-Q.P.x,ln0.y-Q.P.y))+' px)')}
 Q.P.icd=0;press('KeyK');T(2);step(Q.S.lennyOff===1&&!Q.G.npcs.some(o=>o.lenny),'ringing the bell sends Lenny home');
 Q.goScreen?0:0;Q.onEnter();Q.G.mode='play';step(!Q.G.npcs.some(o=>o.lenny),'he stays home on the next screen');
 Q.P.icd=0;press('KeyK');T(2);step(Q.S.lennyOff===0&&Q.G.npcs.some(o=>o.lenny),'ringing again calls him back');Q.S.lenny=0;Q.S.items.bell=0;Q.G.npcs=Q.G.npcs.filter(o=>!o.lenny)}
// Lenny shows up when it matters even while put away: a sealed tee, a gate you can't open, strong wind or weather at the tee
{fresh();Q.S.lenny=1;Q.S.lennyOff=1;Q.S.items.sword=1;const h=Q.HOLES[4],[x,y]=h.key.split(',').map(Number);go(x,y);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.ents=[];Q.S.shards=[Q.HD0+1];
 step(!Q.G.npcs.some(o=>o.lenny),'put away, Lenny is not on the screen');onTee();T(2);const cm=Q.G.npcs.find(o=>o.lenny&&o.cameo);step(!!cm&&Q.G.floats.some(f=>/LENNY: HOLE 2 IS/.test(f.s)),'a sealed tee brings him jogging in to say where hole 2 is');
 for(let i=0;i<600&&Q.G.npcs.some(o=>o.lenny);i++){T(1);if(Q.G.mode!=='play'){adv();Q.G.mode='play';Q.G.dlg=null}}step(!Q.G.npcs.some(o=>o.lenny),'then he jogs off again');
 Q.G.gateHint=0;const e=Q.G.tee;Q.P.x=e.c*16-28;Q.P.y=e.w*16;T(2);step(Q.G.floats.some(f=>/LENNY: NEEDS FLAME ROD, HOLE 3/.test(f.s)),'a gate he can\'t open brings him in to name the item');
 Q.startGolf(10);T(3);const g=Q.G.golf;if(g){g.c.weather='fog';g.ph='aim';g.msg=null;g.lennyAt=null;T(2);step(g.msg&&/LENNY: FOG/.test(g.msg.s),'weather at the tee: he calls it even while away');
  g.c.weather='clear';g.lie={x:g.lie.x,y:g.lie.y-40};g.msg=null;g.c.wind.s=0.02;T(2);step(!g.msg,'light wind away from the tee: he stays quiet');g.lie={x:g.lie.x,y:g.lie.y-20};g.c.wind.s=0.12;T(2);step(g.msg&&/LENNY/.test(g.msg.s),'strong wind: he calls it')}
 Q.G.golf=null;Q.G.mode='play';Q.S.lenny=0;Q.S.lennyOff=0}
// smart tool: facing something only one tool handles, the item button uses that tool and the selection stays
{fresh();go(18,23);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.ents=[];Q.G.npcs=[];Q.S.items.pick=1;Q.S.items.knives=1;Q.S.sel='knives';
 const c=Math.floor((Q.P.x+8)/16),w=Math.floor((Q.P.y+11-14)/16);Q.setTile(c,w,Q.RK);Q.P.dir=0;T(2);
 step(Q.G.smart&&Q.G.smart.k==='pick'&&Q.G.smart.c===c&&Q.G.smart.w===w,'facing a rock, the smart tool is the Pick-Shovel');Q.P.icd=0;Q.P.atk=0;press('KeyK');for(let i=0;i<20;i++)T(1);
 step(Q.G.room.t[w*16+c]!==Q.RK&&Q.S.sel==='knives','the item button breaks the rock and the knives stay selected');
 Q.setTile(c,w,Q.RK);Q.G.ents=[Q.makeEnemy('skeleton',Q.P.x+30,Q.P.y,1)];T(2);step(!Q.G.smart,'with a foe close by, the item button keeps the selected item');Q.G.ents=[];
 Q.S.items.pick=0;Q.S.items.bombs=1;Q.S.bombs=3;Q.setTile(c,w,Q.CR);T(2);step(Q.G.smart&&Q.G.smart.k==='bombs','no Pick-Shovel: a cracked wall picks bombs');Q.S.bombs=0;T(2);step(!Q.G.smart,'with no bombs left, nothing is suggested');
 Q.S.items.flame=1;Q.setTile(c,w,Q.GR);Q.setTile(c,w-2,Q.TH);T(2);step(Q.G.smart&&Q.G.smart.k==='flame','thorns a few tiles ahead pick the Flame Rod');
 Q.S.sel='flame';T(2);step(!Q.G.smart,'no hint when the right tool is already selected');Q.setTile(c,w-2,Q.GR);Q.S.sel='knives'}
// consumables: every mushroom acts on pickup; each potion, scroll and mushroom does its own job
{step(Object.values(Q.SHROOMS).every(m=>!m.bag)&&!Q.INV.some(k=>k.startsWith('m_')),'no mushroom goes in a pouch');step(!Q.CONS.s_storm&&!Q.SHROOMS.iron,'the Storm Scroll and Iron Cap are gone (they doubled Fire/Spore and Power)');
 fresh();go(18,23);Q.P.x=112;Q.P.y=100;Q.G.ents=[];Q.G.mode='play';Q.G.dlg=null;const at=t=>{Q.collectShroom({mt:t,x:Q.P.x,y:Q.P.y});Q.G.mode='play';Q.G.dlg=null};
 at('giant');step(Q.G.bf.giant>0,'a Giant Cap acts the moment it is picked up');
 const e=Q.makeEnemy('skeleton',Q.P.x+30,Q.P.y,1);e.spawn=0;Q.G.ents=[e];const hp0=Q.S.hp,ehp=e.hp;at('boom');step(Q.S.hp===hp0&&(e.dead||e.hp<ehp),'a Boom Cap blasts around Wren without hurting him');
 const e2=Q.makeEnemy('skeleton',Q.P.x+60,Q.P.y,1);e2.spawn=0;Q.G.ents=[e2];at('frost');step(Q.G.bf.frostAura>0&&!e2.frozen,'a Frost Cap gives an aura, not a room freeze');Q.G.hitstop=0;e2.x=Q.P.x+10;e2.y=Q.P.y;T(2);step(e2.frozen>0,'a foe that comes close freezes');
 Q.G.ents=[];at('spring');Q.P.z=0;Q.P.vz=0;press('Space');let top=0;for(let i=0;i<60;i++){T(1);top=Math.max(top,Q.P.z)}step(top>40,'a Spring Cap jumps higher ('+Math.round(top)+')');
 Q.G.bf={};Q.P.st=50;Q.S.inv.p_vigor=1;Q.useCons('p_vigor');const hpv=Q.S.hp;Q.stSpend(30);step(Q.P.st>=99&&Q.G.bf.vigor>0,'a Vigor Potion gives endless stamina');
 Q.G.bf={};Q.S.hp=1;Q.S.inv.p_elixir=1;Q.S.relics.feather=0;Q.P.inv=0;Q.hurtPlayer(4,Q.P.x,Q.P.y);step(Q.S.hp===Q.S.maxHp&&Q.S.inv.p_elixir===0&&Q.G.mode==='play','an Elixir in the pack saves Wren once when he falls')}
// holes follow a route: each tee a short walk from the last; hole 27 keeps the Winter Queen; sealed ruins are warp shrines
{const H=Q.HOLES.map(h=>h.key.split(',').map(Number)),d=[];for(let i=1;i<H.length;i++)d.push(Math.abs(H[i][0]-H[i-1][0])+Math.abs(H[i][1]-H[i-1][1]));
 step(Math.max(...d)<=20&&d.reduce((a,b)=>a+b,0)<=220,'the walk between holes is at most 20 screens ('+Math.max(...d)+'), '+d.reduce((a,b)=>a+b,0)+' in all');
 step(Q.HOLES[0].key===Q.START.join(',')&&Q.DUN[Q.HD0+27].boss.n==='WINTER QUEEN','hole 1 is the start and hole 27 is the Winter Queen');
 step(Q.HOLES.every(h=>Q.HOLE_BOSS[h.kp])&&new Set(Q.HOLES.map(h=>h.kp)).size===27,'every hole has its own keeper');
 fresh();const k=Object.keys(Q.DSCR).find(k=>Q.DSCR[k]!==Q.NDUN),[x,y]=k.split(',').map(Number);go(x,y);Q.P.x=112;Q.P.y=100;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;
 const sh=Q.G.npcs.find(o=>o.shrine);if(step(!!sh,'a sealed ruin has a warp shrine')){Q.S.visited=[Q.HOLES[0].key,Q.HOLES[2].key];Q.S.shards=[1,2,3].map(i=>Q.HD0+i);Q.talkTo(sh);adv();adv();T(2);
  step(Q.G.mode==='warp'&&Q.G.warp.o.some(o=>/NEAR HOLE 4/.test(o.n)),'its rune opens the warp list, with the tee nearest the next hole');Q.G.mode='play'}}
// fights stay tense: a skeleton takes 2 hits early and 4 late with the sword at its cap; elites from hole 14
{fresh();Q.S.items.sword=1;const hits=n=>{Q.S.shards=[...Array(n-1)].map((_,i)=>Q.HD0+i+1);Q.S.swl=Q.swCap();const e=Q.makeEnemy('skeleton',0,0,Q.DUN[Q.HD0+n].lvl);return Math.ceil(e.hp/Q.swordDmg())};
 const h1=hits(1),h14=hits(14),h27=hits(27);step(h1===2&&h14>=3&&h27>=4,'skeleton hits to kill climb: hole 1 '+h1+', hole 14 '+h14+', hole 27 '+h27);
 Q.S.shards=[];Q.enterDungeon(Q.HD0+20);T(60);adv();Q.G.mode='play';const E=Q.TUNE.elite,c0=E.chance;E.chance=1;Q.G.ents=[];Q.spawnList(['skeleton'],6,5);E.chance=c0;
 step(Q.G.ents.length>0&&Q.G.ents.every(e=>e.elite),'deep holes can spawn elites');Q.enterDungeon(Q.HD0+5);T(60);adv();Q.G.mode='play';E.chance=1;Q.G.ents=[];Q.spawnList(['skeleton'],4,5);E.chance=c0;step(Q.G.ents.every(e=>!e.elite),'early holes never do');
 Q.G.ents=[];const mk=k=>{const e=Q.makeEnemy('skeleton',120,60,5);e.spawn=0;e.elite=k;if(k==='tough')e.hp*=2;Q.G.ents.push(e);return e};
 const sp=mk('split');Q.killEnemy(sp);step(Q.G.ents.filter(e=>!e.dead&&e.noCount).length===2,'a splitting elite leaves two small copies');
 Q.G.ents=[];const bl=mk('blink');bl.hp=99;const x0=bl.x,y0=bl.y;Q.hitEnemy(bl,1,bl.x,bl.y);step(Math.hypot(bl.x-x0,bl.y-y0)>40,'a blinking elite jumps away when hit');
 const plain=Q.makeEnemy('skeleton',0,0,5),tg=mk('tough');step(tg.hp===plain.hp*2,'a tough elite has double health');Q.G.ents=[];Q.exitDungeon&&0}
// curve throws: hold the item button with a disc to aim, left/right bends it, letting go throws a curving disc; the eye opens a chest
{fresh();go(18,23);Q.P.x=112;Q.P.y=100;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.ents=[];Q.G.npcs=[];Q.G.smart=null;Q.S.sel='disc_putt';Q.P.dir=0;Q.P.icd=0;Q.G.discOut=0;Q.G.fade=null;Q.G.banner=null;Q.P.inv=0;Q.P.kbx=Q.P.kby=0;Q.P.kb=0;Q.G.hitstop=0;Q.G.dn=0;for(const k of ['bossDie','sceneQ','heartQ','replayQ','rivalQ','golfWait','tutEnter','holeEnter','cardPending'])Q.G[k]=null;
 K.KeyK=1;T(Q.TUNE.curve.hold+2);step(Q.P.daim&&Q.P.daim.t>=Q.TUNE.curve.hold,'holding the item button with a disc starts aiming');const x0=Q.P.x;K.ArrowRight=1;T(10);K.ArrowRight=0;
 step(Q.P.daim&&Q.P.daim.c>0.3&&Q.P.x===x0,'right bends the throw while Wren stays planted');step(Q.curvePath().length>5,'a dotted arc shows the path');K.KeyK=0;T(1);
 const sh=Q.G.shots.find(s=>s.kind==='disc');step(sh&&sh.cv>0&&sh.vy<0&&sh.vx>=0&&sh.vx<0.6,'letting go throws the disc up with a right curve');T(30);step(sh&&sh.vx>0.5,'and it bends right as it flies');
 for(let i=0;i<120&&Q.G.discOut;i++)T(1);Q.G.discOut=0;Q.G.shots=[];Q.P.icd=0;press('KeyK');T(2);const s2=Q.G.shots.find(s=>s.kind==='disc');step(s2&&!s2.cv,'a tap still throws straight');
 Q.G.shots=[];Q.G.discOut=0;Q.enterDungeon(Q.HD0+5);T(60);adv();Q.G.mode='play';const dg=Q.G.dg,rm=dg.list.find(o=>o.curve);if(step(!!rm,'hole 5 has a curve room')){rm.t=Q.dunTiles(rm);Q.setRoom(rm);Q.P.x=112;Q.P.y=124;Q.onEnter();Q.G.mode='play';
  step(!!Q.G.curveEye,'the curve room has its eye');Q.G.shots.push({kind:'disc',cv:0,x:90,y:30,vx:1,vy:0,r:4,from:'p',t:0,maxT:48,fade:0,dmg:1,hit:new Set(),life:999,z:0});T(3);
  step(!Q.G.curveEye&&Q.S.dun[Q.HD0+5].cps===1&&Q.G.picks.some(p=>p.content==='cpuz'),'a disc in the eye opens it and a chest appears')}Q.G.shots=[];Q.G.discOut=0}
// golf keepers (9, 18, 27): guarded against everything until a curved disc dazes them; a straight disc is blocked
{fresh();Q.enterDungeon(Q.HD0+9);T(60);adv();Q.G.mode='play';const b=Q.G.dg.boss;b.t=Q.dunTiles(b);Q.setRoom(b);Q.P.x=112;Q.P.y=124;Q.onEnter();Q.G.mode='play';T(200);adv();Q.G.mode='play';
 const k=Q.G.ents.find(e=>e.boss);if(step(k&&k.gk,'the hole 9 keeper is a golf keeper')){const hp=k.hp;k.inv=0;Q.hitEnemy(k,9,k.x,k.y);step(k.hp===hp,'the sword clangs off its guard');
  const disc=cv=>({kind:'disc',cv,x:k.x+16,y:k.y+18,vx:0,vy:-3,r:4,from:'p',t:0,maxT:40,fade:0,dmg:1,hit:new Set(),life:999,z:0});
  k.inv=0;Q.G.shots.push(disc(0));T(4);step(!(k.daze>0)&&k.hp===hp,'a straight disc is blocked');Q.G.shots=[];Q.G.discOut=0;
  k.inv=0;k.z=0;k.alpha=1;Q.G.shots.push(disc(Q.TUNE.curve.turn*0.6));T(4);step(k.daze>0,'a curved disc dazes it');const px=k.x;T(30);step(k.x===px,'a dazed keeper stands still');
  k.inv=0;Q.hitEnemy(k,4,k.x,k.y);step(k.hp===hp-4*Q.TUNE.gk.dmg,'a dazed keeper takes extra sword damage');k.daze=1;Q.G.hitstop=0;T(3);k.inv=0;const h2=k.hp;Q.hitEnemy(k,4,k.x,k.y);step(k.hp===h2,'the guard comes back')}
 Q.G.shots=[];Q.G.discOut=0;fresh();Q.enterDungeon(Q.HD0+8);T(60);adv();Q.G.mode='play';const b8=Q.G.dg.boss;b8.t=Q.dunTiles(b8);Q.setRoom(b8);Q.P.x=112;Q.P.y=124;Q.onEnter();Q.G.mode='play';T(200);adv();const k8=Q.G.ents.find(e=>e.boss);step(k8&&!k8.gk,'other keepers fight as before')}
// Wren answers at each story beat; the King's glass shadow waits by tee 12 (and 21) once, speaks, and shatters
{for(const b of ['first','nine','eighteen','all'])step(Q.SCENES[b].some(p=>p[1]==='WREN'),'Wren speaks in the '+b+' beat');
 fresh();Q.S.shards=[];for(let i=1;i<=11;i++)Q.S.shards.push(Q.HD0+i);const h=Q.HOLES[11],[x,y]=h.key.split(',').map(Number);go(x,y);Q.P.x=8;Q.P.y=150;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.banner=null;
 const k=Q.G.npcs.find(n=>n.kingGlass===12);if(step(!!k,'the King\'s glass shadow waits by tee 12')){Q.P.x=k.x+10;Q.P.y=k.y+10;T(2);step(Q.G.mode==='dialog'&&Q.S.kingSeen.includes(12),'coming close, he speaks');adv();T(2);step(!Q.G.npcs.some(n=>n.kingGlass),'then he shatters')}
 go(x,y);Q.onEnter();Q.G.mode='play';Q.G.dlg=null;step(!Q.G.npcs.some(n=>n.kingGlass),'he only comes once');
 Q.S.shards.push(Q.HD0+12);const h3=Q.HOLES[12],[x3,y3]=h3.key.split(',').map(Number);go(x3,y3);Q.onEnter();Q.G.mode='play';Q.G.dlg=null;step(!Q.G.npcs.some(n=>n.kingGlass),'not by other tees')}
// HELP pause page: fourth tab, scrolls; touch: every action has a button, E alone reaches every pause page, a held touch item button aims a curve
{fresh();go(18,23);Q.G.mode='play';press('Enter');step(Q.G.mode==='pause','start pauses');for(let i=0;i<3;i++)press('KeyE');step(Q.G.ppage===3,'E reaches the HELP page');press('ArrowDown');step(Q.G.hscr===3,'down scrolls the help');for(let i=0;i<40;i++)press('ArrowDown');step(Q.G.hscr===Q.HELP.length-Q.HELP_ROWS,'it stops at the end');press('KeyQ');step(Q.G.ppage===2,'Q goes back a page');press('Enter');
 step(Q.HELP.every(([c,t])=>t.length<=30),'every help line fits');
 const TO=Q.TOUCH,tp=k=>{TO[k]=1;T(1);TO[k]=0;T(1)};Q.G.mode='play';tp('start');step(Q.G.mode==='pause','touch START pauses');for(let i=0;i<4;i++)tp('cyc');step(Q.G.ppage===0,'touch ITEM button cycles all four pause pages');tp('start');
 const map={atk:'a',item:'i',roll:'b',jump:'j',start:'st',cyc:'r',up:'y',left:'x'};for(const [k,f] of Object.entries(map)){TO[k]=1;Q.poll();step(!!Q.IN[f],'touch '+k+' works');TO[k]=0;Q.poll()}
 Q.G.mode='play';Q.G.ents=[];Q.G.npcs=[];Q.G.smart=null;Q.G.hitstop=0;Q.S.sel='disc_putt';Q.P.icd=0;Q.G.discOut=0;TO.item=1;T(Q.TUNE.curve.hold+3);step(Q.P.daim&&Q.P.daim.t>=Q.TUNE.curve.hold,'holding the touch item button aims a curve');TO.item=0;T(2);Q.G.shots=[];Q.G.discOut=0;
 Q.P.icd=0;TO.cyc=1;T(Q.TUNE.qbar.hold+3);step(Q.G.mode==='qbar','holding the touch item-cycle button opens the quick bar');TO.cyc=0;T(3);Q.G.mode='play'}
// disc weapons (the bow is gone): putter free, midrange 1 gem, driver 2; nothing to fetch; each has its own strength; Tour Bag and the sponsor cut the cost
{fresh();go(18,23);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.ents=[];Q.G.npcs=[];Q.G.smart=null;Q.G.hitstop=0;Q.P.dir=0;Q.G.discOut=0;
 step(!Q.INV.includes('bow')&&!Q.ITEMS.bow,'the bow is gone');Q.S.items.disc_mid=1;Q.S.items.disc_drive=1;
 step(Q.discCost('disc_putt')===0&&Q.discCost('disc_mid')===1&&Q.discCost('disc_drive')===2,'putter free, midrange 1 gem, driver 2');
 Q.S.items.quiver=1;step(Q.discCost('disc_mid')===0&&Q.discCost('disc_drive')===1,'the Tour Bag takes a gem off');Q.S.items.quiver=0;
 Q.S.items.sponsor=1;step(Q.discCost('disc_drive')===0&&Q.discCost('disc_mid')===0,'the sponsor makes every throw free');Q.S.items.sponsor=0;
 Q.S.gems=0;Q.S.sel='disc_putt';Q.G.shots=[];Q.P.icd=0;Q.useItem();Q.P.icd=0;Q.useItem();step(Q.G.shots.filter(s=>s.wep).length===2&&!Q.G.discOut&&Q.S.gems===0,'two free putters in the air at once');
 step(Q.P.icd===Q.TUNE.discWep.icd,'they leave as fast as arrows did');
 for(let i=0;i<90;i++)T(1);step(!Q.G.picks.some(p=>p.kind==='discdrop')&&!Q.G.shots.some(s=>s.wep&&!s.dead),'a weapon disc leaves nothing to fetch');
 Q.S.sel='disc_drive';Q.S.gems=1;Q.G.shots=[];Q.P.icd=0;Q.useItem();step(Q.G.shots.length===0&&Q.S.gems===1,'no driver throw without 2 gems');
 Q.S.gems=5;Q.P.icd=0;Q.useItem();step(Q.S.gems===3&&Q.G.shots.length===1,'a driver throw costs 2 gems');Q.G.shots=[];
 const mk=(t,hp)=>{const e=Q.makeEnemy(t,120,60,0);e.spawn=0;e.inv=0;e.hp=hp;Q.G.ents.push(e);return e};
 const sh=w=>({wep:w,x:100,y:60,vx:1,vy:0,col:'#fff'}),near=(a,b)=>Math.abs(a-b)<1e-6,ref=Q.swordRef();Q.S.dl={};
 let e=mk('skeleton',10);Q.discHit(sh('putt'),e);step(e.stun>0&&near(10-e.hp,ref*0.35),'a putter dazes and chips ('+(10-e.hp).toFixed(2)+')');e.inv=0;Q.discHit(sh('putt'),e);step(!e.dead,'a dazed foe with plenty of hp is not knocked out');
 e=mk('skeleton',ref*0.4);e.stun=60;Q.discHit(sh('putt'),e);step(e.dead,'a putter knocks out a weakened, dazed foe');
 e=mk('knight',10);Q.discHit(sh('putt'),e);step(e.stun===Q.TUNE.discWep.putt.stunHeavy,'heavies shake off a daze sooner');
 e=mk('bat',10);Q.discHit(sh('mid'),e);const bm=10-e.hp;e=mk('skeleton',10);Q.discHit(sh('mid'),e);step(bm>10-e.hp,'the midrange is stronger on fliers');
 e=mk('knight',20);Q.discHit(sh('drive'),e);const kd=20-e.hp;e=mk('knight',20);Q.discHit(sh('mid'),e);step(kd>2*(20-e.hp),'the driver cracks heavy armor, the midrange glances off');
 e=mk('skeleton',20);Q.discHit(sh('drive'),e);const ed=20-e.hp;e=mk('skeleton',20);Q.discHit(sh('mid'),e);const em=20-e.hp;e=mk('skeleton',20);Q.discHit(sh('putt'),e);step(ed>em&&em>20-e.hp,'the driver hits hardest, then the midrange, then the putter');
 {let worst=0;Q.S.items.silver=1;for(const sl of [1,10,30]){Q.S.swl=sl;for(let l=1;l<=20;l++)for(const w of ['putt','mid','drive']){Q.S.dl[w]={l,x:0,st:0,h:0,m:0};for(const t of ['skeleton','bat','knight'])worst=Math.max(worst,Q.discDmg(w,mk(t,5))/Q.swordRef())}}Q.S.items.silver=0;Q.S.swl=1;Q.S.dl={};Q.G.ents=[];
  step(worst<=1+1e-9,'no disc ever hits harder than a sword strike (worst '+worst.toFixed(2)+'x)')}
 // levels: hits earn, misses cost, empty screens count nothing, the cap follows crown pieces
 Q.S.shards=[];for(let i=1;i<=14;i++)Q.S.shards.push(Q.HD0+i);
 const thr=(w,hit,kill)=>Q.discThrowXP({wep:w,foes:1,hits:hit?1:0,kills:kill?1:0});
 Q.S.dl={};Q.discThrowXP({wep:'putt',foes:0,hits:0});step(Q.dlv('putt').x===0&&Q.dlv('putt').m===0,'a throw at an empty screen counts for nothing');
 thr('putt',1);step(Q.dlv('putt').x===1,'a hit earns xp');thr('putt',0);step(near(Q.dlv('putt').x,0.4),'a miss costs xp');
 const run=(w,rate,n)=>{Q.S.dl[w]={l:1,x:0,st:0,h:0,m:0};let a=0;for(let i=0;i<n;i++){a+=rate;const h=a>=1;if(h)a-=1;thr(w,h,0)}return Q.dlv(w).l};
 const good=run('mid',0.9,60),half=run('mid',0.5,60),poor=run('mid',0.4,60);step(good>half&&half>=poor&&poor<=2,'accurate throwing levels faster ('+good+' vs '+half+' vs '+poor+')');
 Q.S.shards=[];Q.G.dcapHint=0;const cap=Q.dlCap();run('drive',1,400);step(Q.dlv('drive').l===cap&&cap<20,'the disc level cap rises with crown pieces ('+cap+')');
 for(let i=1;i<=14;i++)Q.S.shards.push(Q.HD0+i);run('drive',1,2000);step(Q.dlv('drive').l===20,'level 20 at most');
 const d20=Q.discDmg('drive',null);Q.S.dl.drive={l:1,x:0,st:0,h:0,m:0};step(d20>Q.discDmg('drive',null),'a higher level hits harder');
 Q.S.dl={};Q.S.shards=[];Q.G.dcapHint=0;Q.G.banner=null;
 {Q.S.sel='disc_mid';Q.S.gems=9;const e2=mk('skeleton',50);e2.x=Q.P.x;e2.y=Q.P.y-60;Q.P.dir=0;Q.G.shots=[];Q.P.icd=0;Q.useItem();for(let i=0;i<60&&Q.G.shots.some(s=>s.wep&&!s.dead);i++)T(1);
  step(Q.dlv('mid').h===1&&Q.dlv('mid').x>=1,'a thrown midrange that hits a foe counts');Q.G.ents=[];Q.S.dl={}}
 Q.G.ents=[];Q.S.shards=[];for(let i=1;i<=18;i++)Q.S.shards.push(Q.HD0+i);Q.S.beats=['first','nine','eighteen'];Q.storyBeat();step(Q.G.sponsorQ,'18 crown pieces bring the sponsor');
 Q.G.sceneQ=null;Q.G.heartQ=null;Q.G.mode='play';for(let i=0;i<120&&Q.G.mode!=='hold';i++)T(1);step(Q.S.items.sponsor&&Q.G.mode==='hold'&&Q.discCost('disc_drive')===0,'the sponsor deal makes discs free');Q.G.mode='play';Q.S.shards=[]}
// hole of the day: offered at a ruin once a hole is won; same layout all day, a new one tomorrow; first par each day pays, no crown or hearts at stake
{fresh();Q.G.dayFix='2026-11-29T12:00:00';Q.S.shards=[];step(!Q.dailyHole(),'no hole of the day before a hole is won');for(let i=1;i<=6;i++)Q.S.shards.push(Q.HD0+i);
 const a=Q.dailyHole(),b=Q.dailyHole();step(a&&a.n===b.n&&a.n<=6,'the hole of the day is a won hole, the same all day');const ca=Q.golfCourse(a),cn=Q.golfCourse(Q.HOLES[a.n-1]);step(ca.tee.x!==cn.tee.x||ca.bk.x!==cn.bk.x,'with a fresh layout');
 Q.G.dayFix='2026-11-30T12:00:00';const c2=Q.golfCourse(Q.dailyHole());step(c2.bk.x!==ca.bk.x||c2.tee.x!==ca.tee.x,'tomorrow brings another');Q.G.dayFix='2026-11-29T12:00:00';
 const [rx,ry]=Object.keys(Q.DSCR).find(k=>Q.DSCR[k]!==Q.NDUN).split(',').map(Number);go(rx,ry);Q.onEnter();Q.G.mode='play';Q.openWarp();step(Q.G.warp.o[0].daily,'the ruin offers the hole of the day first');press('KeyJ');T(3);
 const g=Q.G.golf;if(step(g&&g.daily&&g.replay,'it opens a daily challenge')){const sh=Q.S.shards.length,mh=Q.S.maxHp,gm=Q.S.gems;g.made=1;g.strokes=g.h.par;g.ph='done';Q.golfFinish();step(Q.S.daily.best===g.h.par&&Q.S.gems===gm+Q.TUNE.daily.par,'par pays gems and sets today\'s best');step(Q.S.shards.length===sh&&Q.S.maxHp===mh,'no crown piece or hearts change');
  Q.startDaily();const g2=Q.G.golf;g2.made=1;g2.strokes=g2.h.par-1;g2.ph='done';Q.golfFinish();step(Q.S.daily.best===g2.h.par-1&&Q.S.gems===gm+Q.TUNE.daily.par,'a better score updates the best, gems once a day')}
 Q.G.dayFix=null;Q.G.golf=null;Q.G.mode='play'}
// pro shop upgrades: a second row, each asks before buying; hazard map, caddie towel, big pack, disc dyes
{fresh();const ps=Object.entries(Q.CAVES).find(([k,c])=>c.type==='proshop');if(step(!!ps,'there is a pro shop')){const st=Q.shopStock(ps[1],0);step(st.filter(o=>o.row).length===4&&st.filter(o=>!o.row).length===2,'it sells two potions and four upgrades');
 Q.S.gems=500;const pk={kind:'shop',item:'u_pack',price:150,x:100,y:112,w:16,h:16,perm:1};Q.G.picks=[pk];Q.collect(pk);step(Q.G.mode==='dialog'&&Q.G.dlg.opts&&Q.S.gems===500,'an upgrade asks first');toOpts();Q.G.dlg.sel=0;press('KeyJ');adv();
 step(Q.S.upg.pack&&Q.S.gems===350&&Q.packCap()===15,'BUY takes the gems and the Big Pack holds 15');step(!Q.shopStock(ps[1],0).some(o=>o.item==='u_pack'),'an owned upgrade leaves the shelf');
 Q.S.upg.towel=1;Q.S.lenny=1;Q.startGolf(5);T(3);const g=Q.G.golf;if(g){const s0=g.strokes;Q.footFault();step(g.strokes===s0,'the towel wipes away the first foot fault');Q.footFault();step(g.strokes===s0+1,'only one per hole')}Q.G.golf=null;Q.G.mode='play';
 const c0=Q.discCol('disc_mid');Q.S.dye='dye_frost';step(Q.discCol('disc_mid')==='#7fd8ff'&&Q.discCol('rd_comet')!=='#7fd8ff','a dye colours your discs (not the rare ones)');Q.S.dye=null;step(Q.discCol('disc_mid')===c0,'without a dye they look as before')}}
// live talk (Claude through the relay), with a fake relay: talkPost is swapped for a function that answers at once, so no network and no cost
{const sent=[];let script=[];const fakeOn=()=>{Q.TALK.url='https://relay.test';Q.TALK.live=true;Q.talkPost=(path,body)=>{sent.push({path,body});return{then(ok,err){try{const r=script.length?script.shift():{line:'Mm.',mood:'bored',act:{type:'none'},replies:[{text:'A'},{text:'B'},{text:'C'}],rapport:0,note:'',end:false};if(r instanceof Error)throw r;return ok(typeof r==='function'?r(path,body):r)}catch(e){err&&err(e)}}}}};
 const turn=(o)=>Object.assign({line:'Well. The apprentice.',mood:'wary',act:{type:'none'},replies:[{text:'I have been awake since the third hole.'},{text:'[trips over a goat] I meant that.'},{text:'Who owns this road?'}],rapport:0,note:'',end:false},o);
 const folkAt=kind=>{for(let y=0;y<Q.WH;y++)for(let x=0;x<Q.WW;x++){const k=x+','+y;if(Q.h2(x,y,555)>=Q.TUNE.folk||Q.NPCAT[k]||Q.ARENA.has(k)||Q.DSCR[k]||Q.BASKETS.has(k)||Q.CAVES[k]||k===Q.START.join(','))continue;go(x,y);Q.onEnter();Q.G.mode='play';Q.G.dlg=null;const n=Q.G.npcs.find(o=>o.wand&&o.sid&&(!kind||o.kind===kind));if(n)return n}return null};
 fresh();fakeOn();const n=folkAt('talk')||folkAt();
 if(step(!!n,'a stranger stands on a seeded screen')){const key=Q.G.room.key;go(...key.split(',').map(Number));Q.onEnter();const n2=Q.G.npcs.find(o=>o.wand);step(n2&&n2.name===n.name&&n2.sid===n.sid,'the same stranger is there on every visit');
  script=[turn({soul:{title:'toll-keeper',gist:'Keeps a toll nobody pays.'},note:'smelled of goat',rapport:1})];Q.talkTo(n2);
  step(Q.G.mode==='talk'&&Q.G.talk.turn&&Q.G.talk.turn.line==='Well. The apprentice.','talking to a stranger opens a live conversation');
  const b=sent.at(-1).body;step(b.speaker.new===true&&b.speaker.trade&&b.speaker.temper&&b.world.next_hole&&Array.isArray(b.secrets)&&b.secrets.length<=5&&b.secrets.every(s=>s.id&&s.what&&s.where)&&/walks up/.test(b.said),'the scene carries the card, the world and up to five real secrets');
  const s=Q.soulOf(n.sid);step(s.title==='toll-keeper'&&s.gist&&s.mem[0]==='smelled of goat'&&s.r===1,'Claude fills in who they are, and they remember Wren');
  step(Q.talkOpts().length===4&&Q.talkOpts()[3].leave,'three replies and LEAVE, nothing to type');
  // a paid hint
  const sec=Q.G.talk.secrets[0];if(sec){script=[turn({line:'There. Now you know.'})];Q.G.talk.turn.replies[0].act={type:'pay',amount:10,for:'hint',id:sec.id};Q.S.gems=50;Q.G.talk.sel=0;press('KeyJ');
   step(Q.S.gems===40&&Q.S.hinted.includes(sec.id),'paying for a hint takes the gems and marks the secret');step(/pays 10 gems/.test(sent.at(-1).body.said),'the character is told Wren paid')}
  // a gift from someone who doesn't like him is ignored
  script=[turn({act:{type:'give',what:'gems',amount:40}})];const g0=Q.S.gems;Q.G.talk.sel=1;press('KeyJ');step(Q.S.gems===g0,'a stranger who barely knows Wren can\'t hand out gems');
  // a job: clear the screen next door, then come back to be paid
  const job=Q.G.talk.jobs.find(j=>j.kind==='clear');if(step(!!job,'a job is built from a real neighbouring screen')){script=[turn({line:'Go on then.'})];Q.G.talk.turn.replies[2].act={type:'job',kind:'clear',target:job.target,reward:30};Q.G.talk.sel=2;press('KeyJ');
   step(s.job&&s.job.target===job.target,'taking the job records it');Q.jobsTick('clear',job.target.slice(2));step(s.job.done===1,'clearing that screen finishes it');
   Q.G.talk.sel=3;press('KeyJ');step(Q.G.mode==='play'&&!Q.G.talk,'LEAVE ends the talk');const gm=Q.S.gems;script=[turn({})];Q.talkTo(n2);step(Q.S.gems===gm+30&&!s.job&&/finished/.test(sent.at(-1).body.memory.told),'coming back pays the reward and tells them');press('KeyL')}
  step(Q.G.mode==='play','B walks away');
  // the relay fails on the first turn: the written lines play instead
  script=[new Error('down')];Q.talkTo(n2);step(Q.G.mode==='dialog','if the relay fails, the old written lines play');adv();
  // a turn that ends the talk leaves only one way out
  script=[turn({end:true})];Q.talkTo(n2);step(Q.talkOpts().length===1&&Q.talkOpts()[0].leave,'when they are done, Wren can only walk on');press('KeyJ')}
 // a thief can rob Wren mid-conversation
 fresh();fakeOn();const th=folkAt('thief');if(th){Q.S.gems=100;script=[turn({act:{type:'steal'},end:true})];Q.talkTo(th);press('KeyJ');step(Q.S.gems<100&&Q.G.ents.some(e=>e.type==='thief'),'a thief can grab the purse and run')}
 // the cast: a beat goes live, then counts as played
 fresh();fakeOn();Q.S.shards=[Q.HD0+1];const st=Q.castState('goose');script=[turn({line:'Rule 4.2. Your back foot. I saw it.'}),turn({end:true})];step(Q.beatTalk('goose',()=>{})&&Q.G.mode==='talk','Goose\'s beat is live');
 step(sent.at(-1).body.beat&&/This meeting is about/.test(sent.at(-1).body.beat.about)&&sent.at(-1).body.speaker.gist,'it carries his card and what the beat is about');press('KeyJ');press('KeyJ');step(st.i===1&&Q.G.mode==='play','ending it moves him on to his next beat');
 // Lenny always knows the way
 fresh();fakeOn();Q.S.lenny=1;go(18,23);script=[turn({})];Q.lennyTalk();step(/hole 1/.test(sent.at(-1).body.beat.must),'Lenny is told the next hole, to say if asked');press('KeyL');
 // story scenes: fetched ahead, played live if they fit, written pages otherwise
 fresh();fakeOn();const pg=Q.SCENES.first.map((p,i)=>'Live page '+(i+1)+'.');script=[{pages:pg}];Q.scenePrefetch('first');Q.playScene('first');step(Q.G.scene.pages[0][2]==='Live page 1.'&&Q.G.scene.pages[0][1]===Q.SCENES.first[0][1],'a fetched scene plays with the same speakers');Q.G.scene=null;Q.G.mode='play';
 script=[{pages:Q.SCENES.first.map(()=>'word '.repeat(60))}];Q.scenePrefetch('first');Q.playScene('first');step(Q.G.scene.pages[0][2]===Q.SCENES.first[0][2],'a page too long for the box keeps its written text');Q.G.scene=null;Q.G.mode='play';
 // offline: no relay, the game still talks
 fresh();Q.TALK.live=false;const n3=folkAt();if(n3){Q.talkTo(n3);step(['dialog','play'].includes(Q.G.mode)&&!Q.G.talk,'with no relay the written lines play')}adv();Q.G.mode='play';Q.TALK.live=false;Q.TALK.url=''}
// everyone talks live: fixed characters, cave keepers and places; thieves and robbers are talked through; side quests of every kind
{const sent=[];let script=[];const fakeOn=()=>{Q.TALK.url='https://relay.test';Q.TALK.live=true;Q.talkPost=(path,body)=>{sent.push({path,body});return{then(ok,err){try{const r=script.length?script.shift():{line:'Mm. '+sent.length,mood:'bored',act:{type:'none'},replies:[{text:'A'},{text:'B'},{text:'C'}],rapport:0,note:'',end:false};if(r instanceof Error)throw r;return ok(r)}catch(e){err&&err(e)}}}}};
 const turn=o=>Object.assign({line:'Hm.',mood:'wary',act:{type:'none'},replies:[{text:'One.'},{text:'Two.'},{text:'Three.'}],rapport:0,note:'',end:false},o);
 const folkAt=kind=>{for(let y=0;y<Q.WH;y++)for(let x=0;x<Q.WW;x++){const k=x+','+y;if(!Q.folkScreen(x,y)||Q.DSCR[k]||Q.BASKETS.has(k)||Q.CAVES[k])continue;if(kind&&Q.folkPeek(x,y).kind!==kind)continue;go(x,y);Q.onEnter();Q.G.mode='play';Q.G.dlg=null;const n=Q.G.npcs.find(o=>o.wand&&o.sid);if(n&&(!kind||n.kind===kind))return n}return null};
 const npcAt=id=>{const k=Object.keys(Q.NPCAT).find(k=>Q.NPCAT[k].includes(id));if(!k)return null;go(...k.split(',').map(Number));Q.onEnter();Q.G.mode='play';Q.G.dlg=null;return Q.G.npcs.find(n=>n.id===id)};
 const endTalk=()=>{for(let i=0;i<12&&Q.G.mode==='talk';i++){if(Q.G.talk&&!Q.G.talk.wait){Q.G.talk.sel=Q.talkOpts().length-1;press('KeyJ')}else T(1)}};
 step(Q.ARENA.size<Q.WW*Q.WH*0.08,'fewer ambush arenas ('+Q.ARENA.size+')');step(Q.TUNE.combat.duel<=0.02&&Q.TUNE.combat.duelGap>=7200,'random champion duels are rarer');
 // a fixed character: live, with its old lines as a sketch only; a tip-giver must still give the tip
 fresh();fakeOn();let n=npcAt('cultist');if(step(!!n,'the cultist stands somewhere')){Q.talkTo(n);const b=sent.at(-1).body;step(Q.G.mode==='talk'&&b.speaker.name==='Brother Vex'&&/never repeat/i.test(b.beat.flavor)&&!b.beat.must,'a fixed character talks live, its old lines only a sketch');endTalk()}
 fresh();fakeOn();n=npcAt('scholar');if(n){Q.talkTo(n);step(/keeping every fact/.test(sent.at(-1).body.beat.must||''),'a tip-giver must still get its tip across');endTalk()}
 // what they said before goes back with them, so they don't repeat it
 fresh();fakeOn();n=npcAt('liar');if(n){script=[turn({line:'The throne? Southwest, under a cow.'})];Q.talkTo(n);endTalk();Q.talkTo(n);step((sent.at(-1).body.memory.said_before||[]).includes('The throne? Southwest, under a cow.'),'their earlier lines go back as said_before');endTalk()}
 // a quest giver: the quest step happens, and its reward still lands when the talk ends
 fresh();fakeOn();n=npcAt('granny');if(n){Q.talkTo(n);step(Q.S.q.cat===1&&/Mittens/.test(sent.at(-1).body.beat.must),'Granny\'s quest starts and the live line must mention Mittens');endTalk();Q.S.q.cat=2;const mh=Q.S.maxHp;Q.talkTo(n);endTalk();T(5);adv();step(Q.S.maxHp>mh||Q.G.heartQ,'the quest reward still arrives after the live talk')}
 // the groundskeeper's cave: the kit arrives at the end of a live talk
 fresh();Q.S.items={disc_putt:1};fakeOn();go(...Q.START);Q.onEnter();Q.enterCave(7);for(let i=0;i<80&&Q.G.room.kind!=='cave';i++)T(1);Q.G.mode='play';Q.G.dlg=null;Q.caveTalk();step(Q.G.mode==='talk'&&sent.at(-1).body.speaker.name==='Old Rowan','Old Rowan talks live in his cave');endTalk();T(3);adv();step(Q.S.items.sword&&Q.S.items.shield,'and still hands over the sword and shield');Q.exitCave();T(60);
 // a landmark speaks as a place and never hands out work
 fresh();fakeOn();const L=Q.LMS.find(l=>l.pay==='lore')||Q.LMS[0];go(...L.key.split(',').map(Number));Q.onEnter();Q.G.mode='play';Q.lmTalk(L.id);step(Q.G.mode==='talk'&&/not a person/.test(sent.at(-1).body.speaker.trade)&&sent.at(-1).body.jobs.length===0,'a landmark talks as a place, with no jobs');endTalk();
 // a thief: Wren talks him down, nothing is stolen, and he stays calm on later visits
 fresh();fakeOn();const th=folkAt('thief');if(step(!!th,'a thief stands on a seeded screen')){Q.S.gems=100;th.x=Q.P.x+6;th.y=Q.P.y;T(2);step(Q.G.mode==='talk'&&/CONFRONTATION/.test(sent.at(-1).body.beat.about),'a thief\'s grab becomes a confrontation');script=[turn({line:'...Fine. Keep it.',end:true})];Q.G.talk.sel=2;press('KeyJ');press('KeyJ');step(Q.S.gems===100&&!Q.G.ents.some(e=>e.type==='thief'),'talked down: nothing stolen, no fight');
  step(Q.soulOf(th.sid).calm===1,'he stays talked down');const k=Q.G.room.key;go(...k.split(',').map(Number));Q.onEnter();const th2=Q.G.npcs.find(o=>o.sid===th.sid);step(th2&&th2.kind==='talk','next visit he is just a local now')}
 // a bandit: picking the fight reply starts the fight
 fresh();fakeOn();const bd=folkAt('bandit');if(bd){bd.x=Q.P.x+20;bd.y=Q.P.y;T(2);step(Q.G.mode==='talk','a bandit stops Wren to talk first');Q.G.talk.turn.replies[0].act={type:'fight'};Q.G.talk.sel=0;press('KeyJ');step(Q.G.ents.some(e=>e.type==='bandit'),'choosing to fight starts the fight')}
 // side quests: carry a message, deliver it, come back paid (and a heart piece if promised)
 fresh();fakeOn();const g=folkAt('talk')||folkAt('sage')||folkAt();if(step(!!g,'a quest giver')){Q.talkTo(g);const dj=Q.G.talk.jobs.find(j=>j.kind==='deliver');if(step(!!dj,'a delivery job names a real person nearby')){
  Q.G.talk.turn.replies[1].act={type:'job',kind:'deliver',target:dj.target,reward:40,msg:'Tell her I kept the ring.',heart:true};Q.G.talk.sel=1;press('KeyJ');const gs=Q.soulOf(g.sid);step(gs.job&&gs.job.kind==='deliver'&&gs.job.msg==='Tell her I kept the ring.','taking it records the message');endTalk();
  const [x,y]=dj.target.slice(2).split(',').map(Number);go(x,y);Q.onEnter();Q.G.mode='play';const r=Q.G.npcs.find(o=>o.sid===dj.target);if(step(!!r,'the person the message is for is there')){Q.talkTo(r);step(gs.job.done===1&&/kept the ring/.test(sent.at(-1).body.memory.delivery||''),'talking to them delivers it, and they hear the message');endTalk()}
  const gm=Q.S.gems,hp0=Q.S.hpc;const [gx,gy]=g.sid.slice(2).split(',').map(Number);go(gx,gy);Q.onEnter();Q.G.mode='play';Q.talkTo(Q.G.npcs.find(o=>o.sid===g.sid));step(Q.S.gems===gm+40&&(Q.S.hpc===hp0+1||Q.G.heartQ)&&!gs.job,'back at the sender: paid, with the promised heart piece');endTalk()}}
 // fetch: bring a potion; find: found secrets finish the job on the next screen
 fresh();fakeOn();const f=folkAt();if(f){Q.talkTo(f);const fj=Q.G.talk.jobs.find(j=>j.kind==='fetch'),sj=Q.G.talk.jobs.find(j=>j.kind==='find');const fs=Q.soulOf(f.sid);
  if(fj){Q.G.talk.turn.replies[0].act={type:'job',kind:'fetch',target:fj.target,reward:25};Q.G.talk.sel=0;press('KeyJ');endTalk();const it=fj.target.slice(5);if(it==='bombs')Q.S.bombs=9;else Q.S.inv[it]=1;const gm=Q.S.gems;Q.talkTo(f);step(Q.S.gems===gm+25&&(it==='bombs'?Q.S.bombs===4:!Q.S.inv[it]),'a fetch job takes the thing and pays');endTalk()}
  if(sj){Q.talkTo(f);Q.G.talk.turn.replies[0].act={type:'job',kind:'find',target:sj.target,reward:30};Q.G.talk.sel=0;press('KeyJ');endTalk();const id=sj.target;if(id.startsWith('m:'))Q.S.opened.push(id);else if(id.startsWith('d:'))(Q.S.dug=Q.S.dug||[]).push(id.slice(2));else if(id.startsWith('lm:'))(Q.S.lm=Q.S.lm||[]).push(+id.slice(3));else if(id.startsWith('c:'))Q.S.caves.push(Q.CAVES[id.slice(2)].id);else if(id.startsWith('cv:'))Q.S.cavr.push(+id.slice(3));
   Q.onEnter();step(fs.job&&fs.job.done===1||Q.secretFound(id)===false,'finding the secret finishes a find job')}}
 Q.TALK.live=false;Q.TALK.url='';Q.G.mode='play'}
// the talk screen: a portrait replaces the minimap, replies are shown whole and scroll to keep the one you're on in view
{fresh();Q.TALK.url='x';Q.TALK.live=true;const LR=[{text:'one '.repeat(30)},{text:'two '.repeat(30)},{text:'three '.repeat(25)}];Q.talkPost=()=>({then(ok){return ok({line:'Hm.',mood:'wary',act:{type:'none'},replies:LR,rapport:0,note:'',end:false})}});go(18,23);
 Q.startTalk({sid:'f:2,2',name:'X',card:{},kind:'talk',npc:{spr:'hd',pal:{}},legacy:()=>{}});step(Q.portraitLook(Q.G.talk.spec).spr==='hd','a person gets a face');step(Q.portraitLook({sid:'lm:1'}).place&&Q.portraitLook({sid:'cast:king'}).king,'places get a stone, the King his own face');
 step(Q.G.talk.turn.replies[0].text.length>100,'long replies arrive whole');const L=window.__frameText();step(L.some(x=>x.s.startsWith('ONE')||x.s.startsWith('one')),'the first reply is drawn');
 press('ArrowDown');press('ArrowDown');window.__frameText();step(Q.G.talk.rsc>0,'moving to a reply below scrolls the list');press('ArrowUp');press('ArrowUp');window.__frameText();step(Q.G.talk.rsc===0,'and back up');
 Q.G.talk.sel=3;press('KeyJ');Q.TALK.live=false;Q.TALK.url='';Q.G.mode='play'}
// harder puzzles: riddles that don't spell it out, the silence spot, and a stuck block slides home
{fresh();const want=k=>Q.HOLES.find(h=>Q.HOLE_PUZ[Q.holeBiome(h)]===k);
 const cr=want('crystals');if(cr){Q.enterDungeon(Q.HD0+cr.n);T(60);adv();const o=Q.G.dg.list.find(r=>r.puz==='crystals');const rd=Q.puzzleRiddle(o);step(!/red|blue|green|gold/i.test(rd)&&!/FIRE|SEA|LEAF|CROWN/.test(rd),'the crystal riddle names no colours and no labels ('+rd+')')}
 const si=want('silence');if(si){fresh();Q.enterDungeon(Q.HD0+si.n);T(60);adv();const o=Q.G.dg.list.find(r=>r.puz==='silence');o.t=Q.dunTiles(o);Q.setRoom(o);Q.P.x=24;Q.P.y=140;Q.onEnter();Q.G.mode='play';Q.G.ents=[];for(let i=0;i<Q.TUNE.puz.silence+30;i++)T(1);step(!Q.G.puz.done,'standing still in the wrong place does nothing');
  Q.P.x=7*16;Q.P.y=2*16+2;for(let i=0;i<Q.TUNE.puz.silence+30;i++){T(1);Q.G.ents=[]}step(Q.G.puz.done,'standing still between the pillars solves it')}
 const bl=want('block');if(bl){fresh();Q.enterDungeon(Q.HD0+bl.n);T(60);adv();const o=Q.G.dg.list.find(r=>r.puz==='block');o.t=Q.dunTiles(o);Q.setRoom(o);Q.P.x=112;Q.P.y=80;Q.onEnter();Q.G.mode='play';Q.G.ents=[];
  const t=Q.G.room.t,b=o.bp.b;t[b[1]*16+b[0]]=Q.DF;let wedge=null;for(const [c,w] of [[1,1],[14,1],[1,9],[14,9]])if(t[w*16+c]===Q.DF){wedge=[c,w];break}if(wedge){t[wedge[1]*16+wedge[0]]=Q.PB;Q.blockStuck();step(Q.G.puz.stuck>0,'a block wedged in a corner is noticed');for(let i=0;i<100;i++){T(1);Q.G.ents=[]}step(Q.G.room.t[b[1]*16+b[0]]===Q.PB&&Q.G.room.t[wedge[1]*16+wedge[0]]===Q.DF,'and it slides back to where it started')}}
 Q.G.mode='play'}
// pause map: a cursor; A on a won hole's tee fast-travels there from the overworld (not from a dungeon); the line under the map says what's been found
{fresh();go(18,23);Q.onEnter();Q.G.mode='play';const h=Q.HOLES[2],d=Q.HD0+3;Q.S.shards=[Q.HD0+1,Q.HD0+2,d];Q.S.dun[d]={unl:[],keys:[],item:1,boss:1,hc:1,hpc:0,cpc:1,vis:[]};
 press('Enter');press('KeyE');step(Q.G.mode==='pause'&&Q.G.ppage===1,'the map page');const [hx,hy]=h.key.split(',').map(Number);Q.G.mcur=[hx-1,hy];press('ArrowRight');step(Q.G.mcur[0]===hx&&Q.G.mcur[1]===hy,'arrows move the map cursor');
 const L=window.__frameText().map(x=>x.s).join('|');step(/HOLE 3: .*MISSING PUZZLE/.test(L.replace(/\|/g,' '))&&/TRAVEL/.test(L),'the cursor on a won hole lists its secrets ('+L.split('|').find(x=>x.startsWith('HOLE 3'))+')');
 press('KeyJ');for(let i=0;i<80&&Q.G.mode!=='play';i++)T(1);T(5);step(Q.G.room.kind==='over'&&Q.G.room.key===h.key,'A travels to that hole\'s tee');
 Q.enterDungeon(Q.HD0+3);T(60);adv();Q.G.mode='play';press('Enter');Q.G.ppage=1;Q.G.mcur=[hx,hy];press('KeyJ');step(Q.G.mode==='pause'&&Q.G.mapMsg>0,'inside a dungeon it says to leave first');press('Enter');
 step(Q.cavSecrets(0).length>=1,'a cavern lists its treasure');Q.G.mode='play'}
// three save slots: each keeps its own game; the title loads the one you pick; erase empties it
fresh();for(let i=0;i<3;i++)Q.eraseSave(i);Q.G.slot=1;Q.S.gems=111;Q.save();Q.G.slot=2;Q.S.gems=222;Q.save();
step(!Q.slotInfo(0)&&Q.loadSave(1).gems===111&&Q.loadSave(2).gems===222,'two slots keep their own games and the third stays empty');
Q.G.mode='title';Q.G.t=100;Q.G.menu=0;Q.G.erase=null;press('ArrowDown');press('ArrowDown');step(Q.G.menu===2,'down moves through the slots');press('KeyJ');T(2);step(Q.G.slot===2&&Q.S.gems===222&&Q.G.mode==='play','A on slot 3 loads slot 3');
Q.G.mode='title';Q.G.t=100;Q.G.menu=1;press('KeyK');step(Q.G.erase===1,'the item button asks to erase a slot');press('KeyJ');step(!Q.slotInfo(1)&&Q.G.erase==null,'A erases it');
Q.G.menu=0;press('KeyJ');T(2);step(Q.G.slot===0&&(Q.G.mode==='scene'||Q.G.mode==='play'),'an empty slot starts a new game');for(let i=0;i<3;i++)Q.eraseSave(i);Q.G.slot=0;
// a saved game loads where it left off
fresh();Q.S.shards=[Q.HD0+1,Q.HD0+2];Q.S.gems=77;Q.S.swl=6;Q.save();Q.S=Object.assign(Q.newState(),Q.loadSave());Q.startLoaded();step(Q.S.shards.length===2&&Q.S.gems===77&&Q.S.swl===6&&Q.G.mode==='play','a saved game loads where it left off');
return {checks:n,bad};"""

# Layout: screens drawn with worst-case values; any text drawn over other text fails.
LAYOUT = PRE + r"""
const res=[];const shot=(name,setup)=>{try{fresh();setup();Q.G.floats=[];Q.G.banner=null;const t0=Q.G.t,ov=new Set(),off=new Set();let n=0;for(let k=0;k<48;k+=4){Q.G.t=t0+k;const L=window.__frameText();n=Math.max(n,L.length);window.__overlaps(L).forEach(x=>ov.add(x+' @t+'+k));window.__offscreen(L).forEach(x=>off.add(x+' @t+'+k))}Q.G.t=t0;res.push({name,n,ov:[...ov],off:[...off]})}catch(e){res.push({name,n:0,ov:['THREW '+e.message],off:[]})}};
const worst=()=>{const S=Q.S;S.maxHp=32;S.hp=31;S.gems=999;S.bombs=99;S.swl=30;S.swx=0;S.hpc=3;S.deaths=123;S.secrets=['a','b','c','d','e','f','g','h','i','j','k','l','m','n','o'];S.shards=[];for(let n=1;n<=27;n++)S.shards.push(Q.HD0+n);
  for(const k in Q.ITEMS)S.items[k]=1;for(const k of Q.CONSK)S.inv[k]=9;for(const hh of Q.HOLES)S.bk[hh.key]={s:hh.par+3,o:hh.n};S.aces=12;S.putts=99};
for(const [x,y] of [[18,23],[0,0],[35,23],[35,0]])shot('overworld HUD '+x+','+y,()=>{worst();go(x,y)});
shot('hole 27 dungeon HUD',()=>{worst();Q.enterDungeon(Q.HD0+27);T(60);Q.G.mode='play'});
shot('throne HUD',()=>{worst();Q.enterDungeon(Q.NDUN);T(60);Q.G.mode='play'});
shot('pause items',()=>{worst();go(18,23);Q.G.mode='pause';Q.G.ppage=0;Q.G.pcur=Q.INV.length-1});
shot('quick bar',()=>{worst();go(18,23)});
shot('quick bar open',()=>{worst();go(18,23);let b=null,bl=-1;for(const k of Q.usable()){const [n,d]=Q.itemInfo(k),l=n.length+d.length;if(l>bl){bl=l;b=k}}Q.S.sel=b;Q.G.qb={i:0,rep:0,t:0};Q.G.mode='qbar'});
shot('quick bar scrolled',()=>{worst();go(18,23);const o=Q.usable();Q.S.sel=o[o.length-1]});
shot('quick bar open last',()=>{worst();go(18,23);const o=Q.usable();Q.S.sel=o[o.length-1];Q.G.qb={rep:0};Q.G.mode='qbar'});
shot('lenny cameo',()=>{worst();Q.S.lenny=1;Q.S.lennyOff=1;go(18,23);Q.G.floats=[];Q.lennyCameo('LENNY: HOLE 27 IS NORTH-WEST');Q.G.floats.push({x:128,y:40,s:'LENNY: NEEDS FLAME ROD, HOLE 3',t:170,c:'#a0d0ff'})});
shot('smart tool icon',()=>{worst();go(18,23);Q.P.x=112;Q.P.y=40;Q.G.ents=[];Q.S.items.pick=1;Q.S.items.knives=1;Q.S.sel='knives';Q.P.dir=0;Q.setTile(7,1,Q.RK);Q.updSmart()});
shot('elite foes',()=>{worst();go(18,23);Q.G.ents=[];['tough','split','blink'].forEach((k,i)=>{const e=Q.makeEnemy('skeleton',60+i*50,60,5);e.spawn=0;e.elite=k;Q.G.ents.push(e)});Q.S.seen={}});
shot('golf keeper guard',()=>{worst();Q.enterDungeon(Q.HD0+9);T(60);Q.G.mode='play';Q.G.dlg=null;const b=Q.G.dg.boss;b.t=Q.dunTiles(b);Q.setRoom(b);Q.P.x=112;Q.P.y=124;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.bossPending=1;Q.G.pendingShut=0;T(2);Q.G.mode='play';Q.G.dlg=null});
shot('king glass talk',()=>{worst();Q.S.shards=[];for(let i=1;i<=20;i++)Q.S.shards.push(Q.HD0+i);const h=Q.HOLES[20],[x,y]=h.key.split(',').map(Number);go(x,y);Q.P.x=8;Q.P.y=150;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;const k=Q.G.npcs.find(n=>n.kingGlass);if(k){Q.P.x=k.x+10;Q.P.y=k.y+10;T(2);for(let i=0;i<200;i++)T(1)}});
shot('pause help top',()=>{worst();go(18,23);Q.G.mode='pause';Q.G.ppage=3;Q.G.hscr=0});
shot('pause help end',()=>{worst();go(18,23);Q.G.mode='pause';Q.G.ppage=3;Q.G.hscr=Q.HELP.length-Q.HELP_ROWS});
shot('pause help discs',()=>{worst();go(18,23);Q.G.mode='pause';Q.G.ppage=3;Q.G.hscr=Q.HELP.findIndex(l=>l[1]==='DISCS')});
shot('sponsor deal',()=>{worst();go(18,23);Q.S.items.sponsor=0;Q.sponsorDeal()});
shot('daily intro',()=>{worst();go(18,23);Q.G.dayFix='2026-11-29T12:00:00';for(let i=1;i<=27;i++)Q.S.shards.push(Q.HD0+i);Q.S.daily={d:Q.dayNum(),best:12,paid:1};Q.startDaily();T(2)});
shot('daily warp menu',()=>{worst();go(18,23);for(let i=1;i<=27;i++)Q.S.shards.push(Q.HD0+i);Q.openWarp()});
shot('pro shop upgrades',()=>{worst();const ps=Object.entries(Q.CAVES).find(([k,c])=>c.type==='proshop');const [x,y]=ps[0].split(',').map(Number);go(x,y);Q.setRoom(Q.caveRoom(ps[1],ps[0]));Q.P.x=112;Q.P.y=140;Q.onEnter();Q.G.mode='play';Q.G.dlg=null});
shot('upgrade ask',()=>{worst();Q.collect({kind:'shop',item:'u_towel',price:120,x:100,y:112,w:16,h:16,perm:1});toOpts()});
shot('golf hazard map',()=>{worst();Q.S.upg.map=1;go(18,23);Q.startGolf(8);T(3);const g=Q.G.golf;g.ph='aim';g.t=200;g.mk={x:g.c.tee.x-120,y:g.c.tee.y-200};g.pv=null});
{const fakeT=o=>{Q.TALK.url='https://relay.test';Q.TALK.live=true;Q.talkPost=()=>({then(ok){return ok(Object.assign({line:'You want to know who owns the seventh fairway, apprentice? Same people who own the rain. Pay the toll or swim the bog, and the bog has opinions about strangers like you.',mood:'scheming',act:{type:'none'},replies:[{text:'The bog and I have an understanding, sir. Mostly.'},{text:'[falls into the toll booth] IS THIS THE TOLL?'},{text:'Who did you used to be, before the toll?'}],rapport:0,note:'',end:false,soul:{title:'toll-keeper of the bog road'}},o))}})};
 const talkShot=(name,o,f)=>shot('talk '+name,()=>{worst();go(18,23);fakeT(o);Q.startTalk({sid:'f:test',name:'Bartholomew Quince',card:{},kind:'talk',legacy:()=>{}});if(f)f()});
 const LR=[{text:'The bog and I have an understanding, sir. Mostly a spiritual one, some of it legal, the rest of it damp and regrettable.'},{text:'[falls into the toll booth, comes out wearing it like a hat] IS THIS THE TOLL? IS THIS HOW I PAY? DO YOU TAKE COMPLIMENTS?'},{text:'Who did you used to be, before the toll and before the bog and before all of this, and do you miss them at all?'}];
 talkShot('long replies first',{replies:LR},()=>{Q.G.talk.sel=0});talkShot('long replies scrolled',{replies:LR},()=>{Q.G.talk.sel=2});talkShot('long replies leave',{replies:LR},()=>{Q.G.talk.sel=3});
 for(const [nm,sid,look,mood] of [['king','cast:king',null,'hostile'],['cat','npc:mittens',{spr:'cat',pal:{g:'#f0a040',w:'#40ff60',p:'#ff90a0'}},'amused'],['place','lm:3',null,'awed'],['drunk','f:5,5',{spr:'hd',pal:{h:'#8a6a4a',d:'#5a4030',r:'#c0a060'}},'drunk']])
  shot('portrait '+nm,()=>{worst();go(18,23);fakeT({mood,soul:{title:'a title long enough to need two lines'}});Q.startTalk({sid,name:'Someone With A Long Name',card:{},kind:'talk',look,legacy:()=>{}})});
 talkShot('turn',{});talkShot('last reply',{},()=>{Q.G.talk.sel=2});talkShot('leave',{},()=>{Q.G.talk.sel=3});talkShot('ended',{end:true});
 talkShot('waiting',{},()=>{Q.G.talk.wait=true;Q.G.talk.waitT=200});talkShot('second page',{line:'word '.repeat(45)},()=>{});
 shot('adults only notice',()=>{worst();Q.ADULT=false;Q.G.mode='title';Q.G.t=16});Q.ADULT=true;Q.TALK.live=false;Q.TALK.url=''}
shot('map cursor on a won hole',()=>{worst();go(18,23);Q.onEnter();const h=Q.HOLES.find(q=>q.n%2&&Q.DUN[Q.HD0+q.n].item);for(let i=1;i<=27;i++)Q.S.shards.push(Q.HD0+i);Q.S.dun[Q.HD0+h.n]={unl:[],keys:[],item:1,boss:1,hc:0,hpc:1,cpc:0,vis:[]};Q.G.mode='pause';Q.G.ppage=1;Q.G.mcur=h.key.split(',').map(Number)});
shot('map travel refused',()=>{worst();go(18,23);Q.G.mode='pause';Q.G.ppage=1;Q.G.mapMsg=60});
shot('curve aim',()=>{worst();go(18,23);Q.G.ents=[];Q.S.sel='disc_putt';Q.P.x=112;Q.P.y=100;Q.P.daim={t:99,c:-0.65,dir:0}});
shot('curve aim edge',()=>{worst();go(18,23);Q.G.ents=[];Q.S.sel='disc_putt';Q.P.x=228;Q.P.y=20;Q.P.daim={t:99,c:1,dir:3}});
shot('quick bar caddie bell',()=>{worst();Q.S.items.bell=1;go(18,23);Q.S.sel='bell';Q.G.qb={rep:0};Q.G.mode='qbar'});
shot('quick bar open first',()=>{worst();go(18,23);Q.S.sel=Q.usable()[0];Q.G.qb={rep:0};Q.G.mode='qbar'});
shot('quick bar open potion',()=>{worst();go(18,23);Q.S.sel='p_stone';Q.G.qb={i:0,rep:0,t:0};Q.G.mode='qbar'});
shot('tee box locked',()=>{worst();Q.S.shards=[];const h=Q.HOLES[4],[x,y]=h.key.split(',').map(Number);go(x,y);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.ents=[];const e=Q.G.tee;Q.P.x=e.c*16+20;Q.P.y=e.w*16+20});
shot('tee box won',()=>{worst();const h=Q.HOLES[4],[x,y]=h.key.split(',').map(Number);go(x,y);Q.P.x=112;Q.P.y=120;Q.onEnter();Q.G.mode='play';Q.G.dlg=null;Q.G.ents=[];const e=Q.G.tee;Q.P.x=e.c*16+20;Q.P.y=e.w*16+20});
shot('cavern cleared flag',()=>{worst();const k=Object.keys(Q.MOUTHAT)[0],[x,y]=k.split(',').map(Number),mo=Q.MOUTHAT[k];Q.S.cavr=[mo.cav];Q.S.opened.push('m:'+k);go(x,y);Q.G.ents=[];const m=Q.CAVS[mo.cav].mouths[mo.mi];Q.P.x=m.cell[0]*16;Q.P.y=m.cell[1]*16+20});
shot('disc rack',()=>{worst();for(const k of Q.GDISCS)Q.S.items[k]=1;Q.S.ng=3;go(18,23);Q.G.mode='pause';Q.G.ppage=2;Q.G.dcur=8});
shot('disc rack weapon levels',()=>{worst();for(const k of Q.GDISCS)Q.S.items[k]=1;Q.S.ng=3;Q.S.dl={putt:{l:20,x:0,st:0,h:9999,m:1},mid:{l:13,x:33,st:0,h:1234,m:5678},drive:{l:3,x:9,st:0,h:0,m:0}};go(18,23);Q.G.mode='pause';Q.G.ppage=2;Q.G.dcur=Q.GDISCS.indexOf('disc_mid')});
shot('disc level in the item box',()=>{worst();Q.S.items.disc_drive=1;Q.S.dl={drive:{l:20,x:0,st:0,h:1,m:0}};Q.S.sel='disc_drive';go(18,23)});
shot('quick bar disc level',()=>{worst();for(const k of ['disc_mid','disc_drive'])Q.S.items[k]=1;Q.S.dl={drive:{l:20,x:0,st:0,h:1,m:0}};Q.S.sel='disc_drive';go(18,23);Q.openQBar()});
shot('disc rack unknown',()=>{worst();for(const k of Q.RDISCS)Q.S.items[k]=0;go(18,23);Q.G.mode='pause';Q.G.ppage=2;Q.G.dcur=6});
shot('disc rack long note',()=>{worst();for(const k of Q.GDISCS)Q.S.items[k]=1;go(18,23);Q.G.mode='pause';Q.G.ppage=2;Q.G.dcur=Q.GDISCS.indexOf('rd_lantern')});
shot('win screen night prompt',()=>{worst();go(18,23);Q.G.mode='win';Q.G.winT=200;Q.G.t=16});
shot('pause map',()=>{worst();go(18,23);Q.G.mode='pause';Q.G.ppage=1;Q.G.pcur=0});
for(const c of [1,2,3])shot('scorecard '+c,()=>{worst();go(18,23);Q.openCard(c);T(60)});
shot('admin menu',()=>{worst();go(18,23);Q.G.adm={i:26,col:1};Q.G.mode='admin'});
shot('admin menu, update save row',()=>{worst();go(18,23);Q.G.adm={i:28,col:0};Q.G.mode='admin'});
shot('warp menu',()=>{worst();go(18,23);for(const hh of Q.HOLES)Q.S.visited.push(hh.key);Q.openWarp()});
shot('dialog',()=>{worst();go(18,23);Q.say('WWWWWWWWWWWWWWWWWWWWWWWWWWWW WWWWWWWWWWWWWWWWWWWWWWWWWWWW WWWWWWWWWWWWWWWWWWWWWWWWWWWW WWWWWWWWWWWWWWWWWWWWWWWWWWWW');T(200)});
shot('marebear duel',()=>{worst();go(18,23);Q.startDuel('marebear',{lvl:9});T(130);Q.G.duel.love=88});
shot('champion duel ready',()=>{worst();go(18,23);Q.startDuel('shadow',{lvl:9});T(20)});
const golf=(name,f)=>shot('golf '+name,()=>{worst();go(18,23);Q.startGolf(27);T(5);const g=Q.G.golf;g.tries=12;g.strokes=9;g.shape=2;g.fails=11;f(g)});
golf('intro',g=>{g.ph='intro';g.t=20});
shot('puzzle sign plates',()=>{worst();go(18,23);Q.say('Four stones remember a footstep. Wake them all before they forget.');Q.G.dlg.ch=999});
shot('landmark lore',()=>{worst();const l=Q.LMS.find(q=>q.nm==='BURIED COLOSSUS');const [x,y]=l.key.split(',').map(Number);go(x,y);Q.S.lm=[l.id];Q.lmTalk(l.id);const d=Q.G.dlg;d.ch=999});
shot('warden stone',()=>{worst();const l=Q.LMS.find(q=>q.kind==='warden');const [x,y]=l.key.split(',').map(Number);go(x,y);Q.lmTalk(l.id);const d=Q.G.dlg;d.ch=999});
shot('landmark banner',()=>{worst();go(18,23);Q.G.banner={s:'BURIED COLOSSUS',t:100}});
const rshot=(name,f)=>shot('replay '+name,()=>{worst();go(18,23);Q.S.bk={};Q.recordScore(Q.HOLES[26],12);Q.startReplay(27);T(3);const g=Q.G.golf;g.tries=12;g.strokes=9;f(g)});
rshot('intro',g=>{g.ph='intro';g.t=20});rshot('retry',g=>{g.ph='retry';g.t=80;g.failed=1});rshot('done',g=>{g.ph='done';g.made=1;g.t=50});
shot('scorecard with medals',()=>{worst();go(18,23);Q.S.bk={};Q.HOLES.forEach((h,i)=>Q.recordScore(h,i%3===0?1:i%3===1?h.par-1:h.par+2));Q.openCard(1);Q.G.card.t=60});
const mshot=(name,f)=>shot('match '+name,()=>{worst();go(18,23);Q.startMatch(2);T(3);const g=Q.G.golf;g.strokes=9;g.match.ks=12;f(g)});
mshot('intro',g=>{g.ph='intro';g.t=20});mshot('aim',g=>{g.ph='aim';g.t=200});mshot('goose throws',g=>{g.ph='rival';g.ra={pts:[g.c.tee.x,g.c.tee.y,g.c.tee.x,g.c.tee.y-40],i:2,msg:'GOOSE: INTO AN OPEN GRAVE! +1',t:1,then:()=>{}};g.msg={s:g.ra.msg,c:'#ff9a70',t:60}});
shot('king match intro',()=>{worst();go(18,23);Q.S.ng=1;Q.startMatch(3);T(3);const g=Q.G.golf;g.ph='intro';g.t=20});shot('king match lose',()=>{worst();go(18,23);Q.S.ng=1;Q.startMatch(3);T(3);const g=Q.G.golf;g.ph='mres';g.t=80;g.match.res='lose';g.strokes=9;g.match.ks=12});
mshot('win',g=>{g.ph='mres';g.t=80;g.match.res='win'});mshot('lose',g=>{g.ph='mres';g.t=80;g.match.res='lose';g.strokes=99});
for(const [nm,py] of [['bottom',40],['top',130]])shot('reply choices '+nm,()=>{worst();go(18,23);Q.P.y=py;Q.ask('MITTENS: Mittens drops something at your feet. It is a very small, very dead mouse.',[['She brought me a mouse.',()=>{}],['I will look after her.',()=>{}],['...Thanks for the tip?',()=>{}]]);const d=Q.G.dlg;d.pi=d.pages.length-1;d.ch=999;d.len=d.pages[d.pi].join('').length;d.sel=1});
shot('sword limit banner',()=>{worst();go(18,23);Q.G.banner={s:'SWORD LIMIT: WIN CROWN PIECES',t:100}});
shot('sword perk banner',()=>{worst();go(18,23);Q.G.banner={s:'LV 25: THIRD-HIT DOUBLE',t:100}});
shot('boss banner',()=>{worst();Q.enterDungeon(Q.HD0+18);T(60);Q.G.mode='play';Q.G.banner={s:Q.DUN[Q.HD0+18].boss.n,t:100}});
for(const bn of ['forest','swamp','desert','grave','volcano'])shot('course '+bn,()=>{worst();go(18,23);const h=Q.HOLES.find(h=>Q.holeBiome(h)===bn);Q.startGolf(h.n);T(5);const g=Q.G.golf;g.ph='intro';g.t=20;g.admin=false});
shot('golf full bag',()=>{worst();go(18,23);for(const k of ['disc_mid','disc_drive','disc_glow','disc_crystal'])Q.S.items[k]=1;Q.startGolf(27);T(5);const g=Q.G.golf;g.ph='aim';g.t=200;g.di=g.bag.indexOf('disc_crystal');g.tries=12;g.strokes=9;g.shape=2});
const prac=(name,f)=>shot('practice '+name,()=>{worst();go(18,23);Q.startGolf(0,1);T(5);const g=Q.G.golf;g.tries=12;g.strokes=9;g.fails=11;f(g)});
prac('intro',g=>{g.ph='intro';g.t=20});prac('aim',g=>{g.ph='aim';g.t=200});prac('power',g=>{g.ph='power';g.pw=1.1});prac('release',g=>{g.ph='rel';g.pw=1;g.rel=0.9});
prac('putt',g=>{g.lie={x:g.c.bk.x,y:g.c.bk.y+25};Q.startPutt()});prac('retry',g=>{g.ph='retry';g.t=80;g.failed=1});prac('done',g=>{g.ph='done';g.made=1;g.t=50});
shot('hud crown complete',()=>{worst();go(18,23);Q.S.shards=[];for(let i=1;i<=27;i++)Q.S.shards.push(Q.HD0+i)});
shot('hud crown new piece',()=>{worst();go(18,23);Q.S.shards=[];for(let i=1;i<=12;i++)Q.S.shards.push(Q.HD0+i);Q.drawHUD();Q.S.shards.push(Q.HD0+20);Q.drawHUD()});
golf('aim',g=>{g.ph='aim';g.t=200;g.mk={x:g.lie.x,y:g.lie.y-210};g.pv=null});
golf('swing up',g=>{g.ph='swing';g.sw={st:'up',n:0.7,p:0,t:9}});golf('swing back',g=>{g.ph='swing';g.sw={st:'back',n:0.2,p:1.08,t:30}});golf('swing foot fault',g=>{g.ph='swing';g.sw={st:'back',n:1.12,p:1.15,t:30};g.msg={s:'GOOSE: FOOT FAULT! +1',c:'#fff',t:50}});
golf('lenny wind',g=>{g.ph='aim';g.msg={s:'LENNY: PUSHES RIGHT, AIM LEFT',c:'#a0d0ff',t:50}});for(const w of ['rain','snow','fog','gusts']){golf('weather intro '+w,g=>{g.c.weather=w;g.ph='intro';g.t=20});golf('weather aim '+w,g=>{g.c.weather=w;g.c.gust=w==='gusts'?0.7:0;g.ph='aim';g.t=200})}
{const wide=()=>{const c=document.createElement('canvas').getContext('2d');c.font=Q.DFONT;return Object.keys(Q.TUNE.golf.discs).sort((a,b)=>c.measureText(Q.discStat(b).nm).width-c.measureText(Q.discStat(a).nm).width)[0]};
 const worstAim=(g,mx)=>{const k=wide();Q.S.items[k]=1;g.bag=[k];g.di=0;g.shape=2;g.lk='rough';g.ph='aim';g.t=200;g.lie={x:g.c.tee.x,y:g.c.tee.y};const M=Q.gDisc().max;g.mk={x:mx==null?g.lie.x:mx,y:g.lie.y-Math.sqrt(Math.max(1,M*M-Math.pow((mx==null?g.lie.x:mx)-g.lie.x,2)))};g.pv=null};
 golf('rough lie',g=>worstAim(g));golf('rough lie, marker left',g=>worstAim(g,g.c.tee.x-120));golf('rough lie, marker right',g=>worstAim(g,g.c.tee.x+120))}
prac('swing',g=>{g.ph='swing';g.sw={st:'up',n:0.5,p:0,t:9}});prac('release',g=>{g.ph='swing';g.sw={st:'back',n:0.3,p:0.9,t:40}});
golf('done over par',g=>{g.ph='done';g.made=1;g.over=1;g.strokes=g.c.par+2;g.t=50});golf('picked up',g=>{g.ph='retry';g.t=80;g.why='PICKED UP';g.failed=1});
const putt=(name,f)=>golf('putt '+name,g=>{g.lie={x:g.c.bk.x+9,y:g.c.bk.y+28};g.c.gr={a:1,s:1};Q.startPutt();f(g.pt)});putt('aim',p=>{p.aim=-8.5});putt('power',p=>{p.ph='pow';p.pw=p.max*0.97;p.t=20});putt('miss',p=>{p.ph='miss';p.t=20;p.res='TOO HARD, FLIES PAST ROLLS AWAY';p.land={x:Q.G.golf.lie.x,y:Q.G.golf.c.bk.y-12}});putt('tap',p=>{p.ph='tap'});putt('in',p=>{p.ph='in';p.made=1;p.t=10;p.res='SLAMMED THE CHAINS!'});
for(const n of [3,8,11,15,19,24])shot('hole '+n+' intro',()=>{worst();go(18,23);Q.startGolf(n);T(5);const g=Q.G.golf;g.ph='intro';g.t=20;g.admin=false;g.c.weather='fog'});
golf('retry heart lost',g=>{g.ph='retry';g.t=80;g.heartLost=1;g.failed=1});
golf('retry',g=>{g.ph='retry';g.t=80;g.heartLost=0;g.fails=1;g.failed=1});
golf('retry no hearts at stake',g=>{g.ph='retry';g.t=80;g.heartLost=0;g.fails=4;g.failed=1;Q.S.golfLost={27:1}});golf('intro leave',g=>{g.ph='intro';g.t=40;g.admin=false});
golf('done',g=>{g.ph='done';g.t=50;g.made=1;g.strokes=1});
golf('message',g=>{g.ph='aim';g.msg={s:'OUT OF BOUNDS! +1',c:'#fff',t:50}});
for(const ph of ['x','y','miss'])golf('putt '+ph,g=>{g.lie={x:g.c.bk.x,y:g.c.bk.y+30};Q.startPutt();g.pt.ph=ph;g.pt.t=10;g.pt.res='SHORT! HITS THE CAGE'});
shot('title',()=>{Q.G.mode='title';Q.G.t=200});
shot('title three slots',()=>{worst();for(let i=0;i<3;i++){Q.G.slot=i;Q.S.time=360000+i;Q.save()}Q.G.slot=0;Q.G.mode='title';Q.G.t=200;Q.G.menu=1});
shot('title erase prompt',()=>{worst();Q.G.slot=2;Q.save();Q.G.slot=0;Q.G.mode='title';Q.G.t=200;Q.G.menu=2;Q.G.erase=2});
for(const nm in Q.SCENES)Q.SCENES[nm].forEach((pg,i)=>shot('scene '+nm+' '+(i+1),()=>{worst();go(18,23);Q.playScene(nm);Q.G.scene.i=i;Q.G.scene.ch=999}));
shot('win',()=>{worst();go(18,23);Q.S.time=359999;Q.G.mode='win';Q.G.winT=300});
const bad=[];for(const r of res){for(const o of r.ov)bad.push(r.name+': "'+o+'" overlap');for(const o of r.off)bad.push(r.name+': "'+o+'" runs off screen')}
return {checks:res.length,bad};"""

STRESS = PRE + r"""
fresh();const S=Q.S;for(const k in Q.ITEMS)S.items[k]=1;S.maxHp=40;S.hp=40;S.bombs=20;S.gems=500;go(18,23);Q.onEnter();
const keys=['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','KeyJ','KeyK','KeyL','Space'];let seed=3;const rnd=()=>{seed=(seed*16807)%2147483647;return seed/2147483647};
const places=[()=>{go(10+Math.floor(rnd()*16),4+Math.floor(rnd()*16));Q.onEnter()},()=>{Q.enterDungeon(Q.HD0+1+Math.floor(rnd()*27));T(50)},()=>{const i=Math.floor(rnd()*Q.CAVS.length),k=[...Q.CAVS[i].cells.keys()][0].split(',').map(Number);Q.setRoom(Q.genCavScreen(i,k[0],k[1]));Q.onEnter()}];
let frames=0;for(let r=0;r<12;r++){places[r%3]();Q.G.mode='play';Q.G.dlg=null;for(let f=0;f<1500;f++){if(f%9===0)for(const k of keys)K[k]=rnd()<0.25?1:0;Q.tick();frames++;
  if(['dialog','hold'].includes(Q.G.mode)&&f%30===0){Q.G.mode='play';Q.G.dlg=null}if(Q.G.mode==='gameover'||S.hp<=2){S.hp=40;Q.G.mode='play'}if(Q.G.mode==='golf'){Q.G.golf=null;Q.G.mode='play'}}}
for(const k of keys)K[k]=0;return {checks:frames,bad:[]};"""

RUN = PRE + r"""
// full run: a bot plays from a new game to the King's fall using only what the game hands out.
// It stands where it would stand, uses the item each gate asks for, opens every chest in each dungeon, beats the keeper and makes par.
const bad=[],ck=(c,m)=>{if(!c)bad.push(m)};let n=0;const step=(c,m)=>{n++;ck(c,m);return !!c};const log=[];
// end a running duel BEFORE any teleport: endDuel() puts back the tiles of the screen the duel started on, so ending it after a move would paint the old screen over the new one
const clear=()=>{if(Q.G.duel)Q.endDuel();Q.G.mode='play';Q.G.dlg=null;Q.G.banner=null;Q.G.fade=null;Q.G.hitstop=0;Q.G.ents=Q.G.ents.filter(e=>e.boss);Q.P.inv=0;Q.G.lastDuelT=1e12;Q.G.duelPending=0;for(const k of ['sceneQ','heartQ','replayQ','rivalQ','cardPending'])Q.G[k]=null};
const drain=()=>{for(let i=0;i<60;i++){if(Q.G.mode==='scene'){K.Enter=1;T(1);K.Enter=0;T(2)}else if(['dialog','hold','fade'].includes(Q.G.mode))adv();else if(Q.G.sceneQ||Q.G.heartQ||Q.G.replayQ||Q.G.rivalQ)T(1);else break}};
const NEED={ember:'flame',crystal:'disc_crystal',obsidian:'flame'};
const calm=()=>{clear();Q.G.npcs=Q.G.npcs.filter(o=>!o.wand)};  // a duel turns the screen into an arena (the ring becomes grass until it ends)
// opening: practice hole, then the groundskeeper's cave on the start screen
Q.newGame();Q.G.scene=null;clear();Q.P.x=112;Q.P.y=120;Q.onEnter();clear();
if(onTee())for(let i=0;i<200&&Q.G.mode!=='golf';i++)T(1);
if(step(Q.G.golf&&Q.G.golf.tut,'the run starts with the practice hole')){const g=Q.G.golf;g.made=1;g.strokes=2;g.ph='done';g.t=120;K.KeyJ=1;T(1);K.KeyJ=0;T(2);drain()}
{clear();Q.setRoom(Q.genScreen(Q.START[0],Q.START[1]));Q.onEnter();clear();Q.enterCave(7);for(let i=0;i<80&&Q.G.room.kind!=='cave';i++)T(1);drain();clear();Q.exitCave();for(let i=0;i<80&&Q.G.room.kind!=='over';i++)T(1);drain();clear()}
step(Q.S.items.sword&&!Q.S.items.bow&&Q.S.items.shield,'the groundskeeper hands over sword and shield (no bow)');
for(let h=1;h<=27;h++){const H=Q.HOLES[h-1],[hx,hy]=H.key.split(',').map(Number);clear();Q.setRoom(Q.genScreen(hx,hy));Q.P.x=112;Q.P.y=120;Q.onEnter();calm();
  const tee=Q.G.tee;if(!step(!!tee,'hole '+h+' has a tee'))break;const gate=tee.gate;
  if(gate){const need=NEED[gate];if(!step(Q.S.items[need]&&(gate!=='obsidian'||Q.S.items.inferno),'hole '+h+' ('+gate+' gate): the '+(gate==='obsidian'?'inferno':need)+' was handed out by an earlier hole'))break;
    // stand in front of the ring and use the item on it
    // stand two tiles out from the middle of a side Wren can reach (the eye's side for crystal), face the ring, use the item
    const R=Q.reachCut(Q.G.room.t);let tried=0;
    for(let s=0;s<4&&!Q.S.opened.includes(Q.GATE_PRE[gate]+H.key);s++){const [dx,dy]=Q.DIRS[s],sc=tee.c+2*dx,sw=tee.w+2*dy;if(sc<0||sc>15||sw<0||sw>10||!R[sw*16+sc])continue;
      if(gate==='crystal'&&Q.G.room.t[(tee.w+dy)*16+tee.c+dx]!==Q.EY)continue;tried++;const si=sw*16+sc;if(Q.G.room.t[si]===Q.BU||Q.G.room.t[si]===Q.CR)Q.setTile(sc,sw,Q.GR);Q.P.x=sc*16;Q.P.y=sw*16-4;Q.P.dir=(s+2)%4;Q.P.z=0;Q.S.sel=need;Q.G.discOut=0;Q.G.shots=[];Q.G.ents=[];
      for(let k=0;k<3&&!Q.S.opened.includes(Q.GATE_PRE[gate]+H.key);k++){calm();step(!Q.G.duel,'no duel in progress at hole '+h+' ring');Q.P.x=sc*16;Q.P.y=sw*16-4;Q.P.dir=(s+2)%4;Q.P.z=0;Q.S.sel=need;Q.G.discOut=0;Q.G.shots=[];Q.G.ents=[];Q.P.icd=0;Q.G.hitstop=0;Q.G.mode='play';Q.G.dlg=null;Q.useItem(need);const sx0=Q.G.shots.length;let path=[];for(let i=0;i<80;i++){T(1);if(Q.G.duel||Q.G.mode!=='play'){path.push('['+(Q.G.duel?'duel':Q.G.mode)+']');drain();calm()}const sh=Q.G.shots[0];if(sh&&i%6==0)path.push(Math.round(sh.x)+','+Math.round(sh.y))}if(!Q.S.opened.includes(Q.GATE_PRE[gate]+H.key))log.push('h'+h+' s'+s+' at '+Q.P.x+','+Q.P.y+' tee '+tee.c+','+tee.w+' shots '+sx0+' '+path.join(' '));Q.G.discOut=0;Q.G.ents=[]}}
    step(tried,'hole '+h+': Wren can stand in front of the '+gate+' ring');
    if(!step(Q.S.opened.includes(Q.GATE_PRE[gate]+H.key),'hole '+h+': the '+need+' opens the '+gate+' ring'))break}
  Q.S.sel=null;clear();if(onTee())waitDun();if(!step(Q.G.room.kind==='dun'&&Q.G.dn===Q.HD0+h,'hole '+h+': the tee drops into its dungeon (mode '+Q.G.mode+')'))break;
  const dg=Q.G.dg,d=Q.HD0+h;
  // every room: open what is there (keys, the item, heart container, puzzle prizes once solved)
  for(const o of dg.list){if(o.boss)continue;o.t=Q.dunTiles(o);Q.setRoom(o);Q.P.x=112;Q.P.y=124;Q.onEnter();clear();Q.G.ents=[];if(o.curve&&Q.G.curveEye)Q.curveSolve();if(o.puz){Q.S.dun[d].hps=1;Q.setRoom(o);Q.onEnter();clear()}
    Q.roomRewards(o,0);for(const pk of Q.G.picks.filter(p=>p.kind==='chest')){Q.openChest(pk);pk.dead=1;drain();clear()}T(2)}
  if(Q.DUN[d].item)step(Q.S.dun[d].item===1,'hole '+h+' gives the '+Q.DUN[d].item);
  const b=dg.boss;b.t=Q.dunTiles(b);Q.setRoom(b);Q.P.x=112;Q.P.y=124;Q.onEnter();clear();T(200);const boss=Q.G.ents.find(e=>e.boss);if(!step(!!boss,'hole '+h+' keeper appears'))break;
  if(boss.gk){step(!Q.hitEnemy(boss,5,boss.x,boss.y),'hole '+h+' keeper is guarded');boss.inv=0;Q.keeperDisc(boss,{cv:Q.TUNE.curve.turn*0.8,dmg:1});step(boss.daze>0,'hole '+h+': a curved disc dazes the keeper')}
  boss.inv=0;Q.hitEnemy(boss,99999,boss.x,boss.y);for(let i=0;i<300&&Q.G.mode!=='golf';i++){T(1);if(['dialog','hold'].includes(Q.G.mode))adv()}
  const g=Q.G.golf;if(!step(g&&g.c,'hole '+h+' challenge starts'))break;
  const da=Q.TUNE.golf.discAt[h];if(da)step(Q.S.items[da],'hole '+h+' keeper drops the '+da);
  // the bag in hand must reach: the longest disc owned covers the course in par strokes
  {const mx=Math.max(...g.bag.map(k=>Q.discStat(k).max||0));step(mx*(H.par-1)+Q.PUTT_FT>=g.c.L*0.9,'hole '+h+': the discs handed out so far reach ('+mx+' ft x'+(H.par-1)+' vs '+g.c.L+')')}
  g.lie={x:g.c.bk.x,y:g.c.bk.y+12};g.strokes=H.par-2;g.ph='land';g.lt=1;T(3);if(g.ph==='putt'){const p=g.pt;T(12);p.aim=p.ideal;press('KeyJ');T(6);p.pw=p.E;press('KeyJ');T(45)}
  for(let i=0;i<600&&Q.G.mode==='golf';i++){T(1);if(i%30===0){K.KeyJ=1;T(1);K.KeyJ=0}}drain();
  if(!step(Q.S.shards.includes(d),'hole '+h+' gives its crown piece'))break;
  Q.exitDungeon();T(60);drain();clear();log.push(h)}
step(Q.S.shards.length===27,'all 27 crown pieces ('+Q.S.shards.length+')');
// the throne: its door opens with 27 pieces; the King falls; the ending plays
{step(Q.pieces()>=Q.NSH,'the throne door is open');Q.enterDungeon(Q.NDUN);T(60);drain();clear();
 const b=Q.G.dg.boss;b.t=Q.dunTiles(b);Q.setRoom(b);Q.P.x=112;Q.P.y=124;Q.onEnter();T(3);drain();clear();T(200);drain();clear();const k=Q.G.ents.find(e=>e.boss);
 if(step(!!k,'the Obsidian King appears')){k.inv=0;for(let i=0;i<20&&!k.dead;i++){k.inv=0;Q.hitEnemy(k,99999,k.x,k.y);T(5)}for(let i=0;i<900&&!['win','scene'].includes(Q.G.mode);i++){T(1);if(['dialog','hold'].includes(Q.G.mode))adv()}
  for(let i=0;i<40&&Q.G.mode==='scene';i++){K.Enter=1;T(1);K.Enter=0;T(30)}step(Q.G.mode==='win','beating the King wins the game (mode '+Q.G.mode+')')}}
return {checks:n,bad,info:'holes played: '+log.filter(x=>typeof x==='number').length+(log.some(x=>typeof x!=='number')?' | '+log.filter(x=>typeof x!=='number').join(' | '):'')};"""

SUITES = {'world': WORLD, 'golf': GOLF, 'flows': FLOWS, 'layout': LAYOUT, 'stress': STRESS, 'run': RUN}

async def run(names):
    from playwright.async_api import async_playwright
    url = build_copy()
    failed = 0
    async with async_playwright() as p:
        kw = {'executable_path': os.environ['CHROME']} if os.environ.get('CHROME') else {}
        browser = await p.chromium.launch(**kw)
        for name in names:
            page = await browser.new_page(viewport={'width': 600, 'height': 640})
            errs = []
            page.on('pageerror', lambda e: errs.append(str(e)))
            page.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
            await page.goto(url)
            await page.evaluate("""async()=>{await document.fonts.load("8px 'Press Start 2P'");await document.fonts.load("8px Silkscreen")}""")
            if not await page.evaluate("""()=>document.fonts.check("8px Silkscreen")&&document.fonts.check("8px 'Press Start 2P'")"""):
                sys.exit('tests: the fonts in tests/fonts did not load')
            await page.wait_for_timeout(700)
            await page.keyboard.down('Enter'); await page.wait_for_timeout(120); await page.keyboard.up('Enter')
            await page.wait_for_timeout(500)
            t0 = time.time()
            try:
                r = await page.evaluate('()=>{' + SUITES[name] + '}')
            except Exception as e:
                r = {'checks': 0, 'bad': ['suite threw: ' + str(e).splitlines()[0]]}
            bad = list(r.get('bad', [])) + ['console error: ' + e for e in errs]
            ok = not bad
            failed += 0 if ok else 1
            print('%-7s %s  %s checks  %.0fs' % (name, 'PASS' if ok else 'FAIL', r.get('checks', 0), time.time() - t0))
            if r.get('info'):
                print('        ' + r['info'])
            for b in bad[:30]:
                print('        - ' + b)
            if len(bad) > 30:
                print('        ... and %d more' % (len(bad) - 30))
            await page.close()
        await browser.close()
    return failed

if __name__ == '__main__':
    names = sys.argv[1:] or list(SUITES)
    unknown = [n for n in names if n not in SUITES]
    if unknown:
        sys.exit('unknown suite(s): %s (have: %s)' % (', '.join(unknown), ', '.join(SUITES)))
    sys.exit(1 if asyncio.run(run(names)) else 0)
