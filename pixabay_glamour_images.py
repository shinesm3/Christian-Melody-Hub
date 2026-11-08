#!/usr/bin/env python3
"""Fetch popular, safe, licensed fashion images from Pixabay for a glamour Reel."""
from __future__ import annotations
import hashlib, json, os, re, time
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parent
QUEUE=ROOT/"review_queue"
CACHE=ROOT/"pixabay_image_cache.json"
API="https://pixabay.com/api/"
TERMS=[
 "glamorous fashion editorial portrait",
 "elegant evening gown fashion model",
 "luxury saree fashion portrait",
 "couture fashion editorial",
 "beauty fashion portrait studio",
 "red carpet fashion style",
]
HEADERS={"User-Agent":"PopcornMollywood-Reels/1.0"}
def read_json(path, default):
 try:return json.loads(path.read_text(encoding="utf-8"))
 except (OSError,json.JSONDecodeError):return default
def main():
 key=os.getenv("PIXABAY_API_KEY","").strip()
 if not key: raise SystemExit("PIXABAY_API_KEY is missing. Add your Pixabay API key in GitHub Actions secrets.")
 QUEUE.mkdir(parents=True,exist_ok=True)
 cache=read_json(CACHE,{})
 history=read_json(ROOT/"published.json",{"used_photo_hashes":[],"publications":[]})
 used=set(history.get("used_photo_hashes",[]))
 run=int(os.getenv("GITHUB_RUN_NUMBER","1"))
 query=TERMS[(run-1)%len(TERMS)]
 cache_key=re.sub(r"[^a-z0-9]+","_",query.lower()).strip("_")
 entry=cache.get(cache_key,{})
 if time.time()-float(entry.get("saved_at",0))<86400:
  hits=entry.get("hits",[])
 else:
  resp=requests.get(API,params={"key":key,"q":query,"image_type":"photo","orientation":"vertical","category":"fashion","safesearch":"true","order":"popular","per_page":50,"min_width":800,"min_height":1200},headers=HEADERS,timeout=45)
  resp.raise_for_status()
  hits=resp.json().get("hits",[])
  cache[cache_key]={"saved_at":time.time(),"hits":hits}
  CACHE.write_text(json.dumps(cache,indent=2),encoding="utf-8")
 photos=[]
 for hit in hits:
  url=hit.get("largeImageURL") or hit.get("webformatURL")
  page=hit.get("pageURL")
  author=hit.get("user")
  if not url or not page or not author: continue
  try:
   r=requests.get(url,headers=HEADERS,timeout=45);r.raise_for_status()
   data=r.content
   if len(data)<15000:continue
   digest=hashlib.sha256(data).hexdigest()
   if digest in used or any(x["sha256"]==digest for x in photos):continue
   ext=".jpg"
   path=QUEUE/f"pixabay_{len(photos)+1:02d}{ext}"
   path.write_bytes(data)
   photos.append({"file":path.name,"sha256":digest,"file_page_url":page,"author":author,"license":"Pixabay Content License","license_url":"https://pixabay.com/service/license-summary/","title":hit.get("tags",""),"likes":hit.get("likes",0),"downloads":hit.get("downloads",0)})
   if len(photos)>=5:break
  except requests.RequestException as e:
   print(f"[skip] Could not download candidate: {e}")
 if len(photos)<3:raise SystemExit(f"Only {len(photos)} unused safe fashion photos found for '{query}'; need at least 3. Nothing published.")
 spotlight={"actress":"Glamorous Fashion Trends","facts":["A curated fashion-editorial lookbook featuring elegant styling and contemporary glamour.","Fresh fashion inspiration selected from popular Pixabay image results.","Unofficial fashion inspiration edit; models are not identified as celebrities or endorsers."],"wikipedia_url":"","photos":photos,"media_type":"PIXABAY_LICENSED_FASHION_SPOTLIGHT","caption_ml":"Glamorous Fashion Trends | Fashion Edit","hashtags":["#FashionTrends","#Glamour","#FashionEditorial","#StyleInspiration","#PopcornMollywood"],"disclosure":"Unofficial fashion inspiration edit."}
 (QUEUE/"spotlight.json").write_text(json.dumps(spotlight,ensure_ascii=False,indent=2),encoding="utf-8")
 (QUEUE/"reel_01.json").write_text(json.dumps(spotlight,ensure_ascii=False,indent=2),encoding="utf-8")
 (QUEUE/"manifest.json").write_text(json.dumps({"items":[spotlight],"media_source":"Pixabay Content License","search_query":query,"review_status":"PENDING_REVIEW"},ensure_ascii=False,indent=2),encoding="utf-8")
 print(f"[ok] Prepared {len(photos)} unused Pixabay photos for '{query}' (popular results).")
 for p in photos:print(f"[credit] {p['author']} | Pixabay Content License | {p['file_page_url']}")
if __name__=="__main__":main()
