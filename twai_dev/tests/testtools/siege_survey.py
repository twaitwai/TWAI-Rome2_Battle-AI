import os, sys, math, json, traceback, importlib.util
HERE=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,HERE)
def load(p,n):
    s=importlib.util.spec_from_file_location(n,p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
import twai_stadt as S, twai_siege as SG
T=load(HERE+"/twai_tactics.py","tac"); X=load(HERE+"/twai_exec.py","exe")
KARTEN=sys.argv[1] if len(sys.argv)>1 else os.path.join(HERE,"..","..","twai_mod","data","twai_karten")
DB = {
    "foot": {"role": "melee_inf", "armour": 40, "melee_defence": 20, "melee_attack": 15, "speed_walk": 1.5, "speed_run": 3.2},
    "archer": {"role": "missile_inf", "missile": {"type": "arrow", "range": 155}, "armour": 5, "melee_defence": 5, "melee_attack": 5, "speed_walk": 1.5, "speed_run": 4.0},
    "cav": {"role": "shock_cav", "armour": 40, "melee_defence": 20, "melee_attack": 20, "speed_walk": 1.5, "speed_run": 8.0},
    "general": {"role": "general", "armour": 50, "melee_defence": 30, "melee_attack": 25},
}
def U(uid, typ, x, z, men=210, width=37.0, alt=None, moving=False):
    kind = {"archer": "ranged", "cav": "cav", "general": "cav"}.get(typ, "inf")
    d = DB[typ]
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "visible": True, "ammo": 100.0 if d.get("missile") else None,
            "range": (d.get("missile") or {}).get("range"), "width": width, "alt": alt, "general": typ == "general",
            "spear": False, "moving": moving, "bearing": 90.0, "under_fire": False, "idle": False, "hidden": False, "ctl": False}
def state(units, tick, b=None):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": b or {}}
def g(mx,my): return (2*mx-1024, 1024-2*my)
def cen(poly): 
    xs=[g(*p) for p in poly]; return (sum(p[0] for p in xs)/len(xs), sum(p[1] for p in xs)/len(xs))

def tac(role, city, LOG):
    t = T.Tactician(T.UnitDB(data=DB), log=lambda s: LOG.append(s))
    t.battle = {"kind": "siege", "ai": role, "text": "BATTLE TYPE SIEGE"}
    t.city, t.city_ok = city, True
    t.place_fn = city.place_of
    return t

def army(side, c, n_off=0):
    x,z=c; p="A" if side=="A" else "E"
    u=[U(p+"1.1","general",x,z,men=48,width=14)]
    for i in range(2,6): u.append(U(p+"1.%d"%i,"foot",x+8*i,z+12*i,width=37))
    for i in range(6,9): u.append(U(p+"1.%d"%i,"foot",x-10*i,z+6*i,width=7,men=144))
    u.append(U(p+"1.9","foot",x-30,z-30,width=9,men=144))
    for i in (10,11): u.append(U(p+"1.%d"%i,"archer",x+15*i,z-10,width=30,men=132))
    u.append(U(p+"1.12","cav",x-60,z,width=20,men=60))
    return u

def ground(units, alt=2.0):
    for u in units:
        if u["alt"] is None: u["alt"]=alt

res=[]
for tile,size in S.all_cities(KARTEN):
    r={"city":tile+"|"+size}
    try:
        c=S.CityModel(KARTEN,tile,size)
    except Exception as e:
        r["load_error"]=repr(e)[:150]; res.append(r); continue
    r["walled"]=bool(getattr(c,"walled",False)); r["gates"]=len(c.gates); r["pieces"]=len(c.pieces or [])
    r["l28"]=len(SG._lines(c,28)); r["l35"]=len(SG._lines(c,35))
    if not r["walled"] or c.inside is None:
        res.append(r); continue
    dep=c.city.deploy
    r["inside_src"]=getattr(c,"inside_src",None)
    pts=[g(*p) for al,bs in dep.items() for b in bs for p in b]
    outp=sorted([p for p in pts if c.is_inside(*p) is False], key=lambda p: math.dist(p,c.plaza))
    if not outp:
        r["note"]="no deployment outside"; res.append(r); continue
    ac=outp[len(outp)//2]; dc=tuple(c.plaza)
    # ---- attack
    LOG=[]
    try:
        t=tac("attacker",c,LOG)
        a=army("A",ac); e=army("E",dc); ground(a); ground(e)
        r["att_on"]=t.siege_att()
        for tk in range(1,52):
            t.step(state(a+e,tk))
        sa=t.siege_attack
        if sa and sa.sector:
            st=sa.sector["stage"]; r["gate"]=sa.sector["gate"]["name"]; r["docks"]=len(sa.sector["docks"])
            r["stage_tower_m"]=round(min((math.dist(st,p) for p in c.tower_pts), default=999))
            d35=[SG.dock_dist(c,*p["pos"]) for p,_f in sa.sector["docks"]]
            r["dock_d35_max"]=round(max([d for d in d35 if d is not None], default=-1),1)
            r["kinds"]="".join(sorted({k[0] for k in sa.kinds.values()}))
            # move army to staging and step: jobs
            for u in a: u["x"],u["z"]=st[0]+(hash(u["id"])%30)-15, st[1]+(hash(u["id"])%20)-10
            for tk in range(52,58): t.step(state(a+e,tk))
            jobs=sa.jobs
            r["jobs"]=" ".join("%s:%s"%(uid[3:],("G" if j["what"]=="gate" else "W")) for uid,j in sorted(jobs.items()))
        else:
            r["att_err"]="no sector"
    except Exception:
        r["att_exc"]=traceback.format_exc().strip().splitlines()[-1][:200]
        r["att_tb"]=traceback.format_exc()[-800:]
    # ---- defence
    LOG=[]
    try:
        t=tac("defender",c,LOG)
        own=army("A",dc); foe=army("E",ac); ground(own); ground(foe)
        r["def_on"]=t.siege_def()
        tg=SG.walk_point(c,*ac) if SG.has_walkway(c) else c.wall_point(ac) if hasattr(c,"wall_point") else dc
        for tk in range(1,121):
            # enemy carriers move toward the wall at 1.35 m/s, others at 1.4
            for u in foe:
                dx,dz=tg[0]-u["x"],tg[1]-u["z"]; d=math.hypot(dx,dz)
                if d>25: u["x"]+=dx/d*1.4; u["z"]+=dz/d*1.4; u["moving"]=True
            plan,ab=t.step(state(own+foe,tk))
        r["carriers"]=len(t.carriers)
        r["walldef"]=len(getattr(t,"wall_def",[]) or [])
        homes=[t.siege_home[u] for u in (t.wall_def or []) if u in t.siege_home]
        if homes and SG.has_walkway(c):
            r["home_d28_max"]=round(max(SG._nearest(SG._lines(c,28),*h)[0] for h in homes),2)
        r["dock_log"]=sum(1 for l in LOG if "goes up to the tower dock" in l)
    except Exception:
        r["def_exc"]=traceback.format_exc().strip().splitlines()[-1][:200]
        r["def_tb"]=traceback.format_exc()[-800:]
    res.append(r)
    print(json.dumps({k:v for k,v in r.items() if not k.endswith("_tb")}), flush=True)
json.dump(res,open(os.path.join(HERE,"testtools","siege_survey_result.json"),"w"),indent=1)
