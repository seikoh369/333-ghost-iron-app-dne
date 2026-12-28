# MISTRESS Cloud Hand v4 — transactional outbound-only agent
import os, json, time, base64, requests, subprocess, pathlib, uuid
OWNER="seikoh369"
REPO="333-ghost-iron-app-dne"
BRANCH="main"
PREFIX=".mistress-hand"
TOKEN=os.environ.get("MISTRESS_GH_TOKEN","")
if not TOKEN: raise SystemExit("Set MISTRESS_GH_TOKEN to your GitHub token first")
AGENT=str(uuid.uuid4())
ROOT=pathlib.Path.home()/".mistress-hand"
ROOT.mkdir(exist_ok=True)
HEAD={"Authorization":"Bearer "+TOKEN,"Accept":"application/vnd.github+json"}
def path(name):
 return f"https://api.github.com/repos/{OWNER}/{REPO}/contents/{PREFIX}/{name}"
def read(name):
 r=requests.get(path(name),headers=HEAD,params={"ref":BRANCH},timeout=30)
 if r.status_code==404:return [],None
 r.raise_for_status();j=r.json()
 return json.loads(base64.b64decode(j["content"])),j["sha"]
def write(name,data,sha=None):
 body={"message":"cloud hand: "+name,"branch":BRANCH,"content":base64.b64encode(json.dumps(data,indent=2).encode()).decode()}
 if sha:body["sha"]=sha
 r=requests.put(path(name),headers=HEAD,json=body,timeout=30);r.raise_for_status()
def beat():
 try:
  _,sha=read("heartbeat.json")
  write("heartbeat.json",{"t":int(time.time()*1000),"agent":"laptop","agentId":AGENT,"cwd":os.getcwd(),"capabilities":["read","write","run"]},sha)
 except Exception as e:print("heartbeat:",e)
def work(job):
 k=job.get("kind");p=job.get("payload",{})
 if k=="read":
  f=(ROOT/p.get("path","")).resolve()
  if ROOT.resolve() not in f.parents and f!=ROOT.resolve():raise ValueError("path outside work folder")
  return {"output":f.read_text(errors="replace")[:120000]}
 if k=="write":
  f=(ROOT/p.get("path","")).resolve()
  if ROOT.resolve() not in f.parents:raise ValueError("path outside work folder")
  f.parent.mkdir(parents=True,exist_ok=True);f.write_text(p.get("text",""))
  return {"output":"wrote "+str(f)}
 if k=="run":
  allowed=["python","python3","node","npm","npx","git","ls","dir","pwd","cat"]
  cmd=p.get("argv",[])
  if not isinstance(cmd,list) or not cmd or pathlib.Path(cmd[0]).name not in allowed:raise ValueError("command not on allowlist")
  r=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,timeout=p.get("timeout",120))
  return {"output":(r.stdout+r.stderr)[-120000:],"exitCode":r.returncode}
 return {"output":"agent extension required for kind: "+k}
def claim(job):
 try:
  jobs,sha=read("jobs.json")
  for current in jobs:
   if current.get("id")==job.get("id"):
    if current.get("status")!="queued":return False
    current["status"]="running";current["claimedBy"]=AGENT;current["claimedAt"]=int(time.time()*1000)
    write("jobs.json",jobs,sha)
    return True
 except Exception as e:print("claim:",e)
 return False
def complete(job):
 try:
  jobs,sha=read("jobs.json")
  for current in jobs:
   if current.get("id")==job.get("id"):
    current.update(job);write("jobs.json",jobs,sha);return True
 except Exception as e:print("complete:",e)
 return False
def results(done):
 try:
  old,sha=read("results.json")
  if not isinstance(old,list):old=[]
  known={x.get("id") for x in old}
  old.extend(x for x in done if x.get("id") not in known)
  write("results.json",old[-100:],sha)
 except Exception as e:print("results:",e)
print("MISTRESS cloud hand online. Work folder:",ROOT)
while True:
 try:
  beat()
  jobs,sha=read("jobs.json")
  for job in jobs:
   if job.get("status")=="queued" and claim(job):
    print("working:",job.get("title"))
    try:job.update(work(job));job["status"]="done"
    except Exception as e:job["status"]="failed";job["error"]=str(e)
    job["completedAt"]=int(time.time()*1000)
    results([job]);complete(job)
 except Exception as e:print("poll:",e)
 time.sleep(15)
