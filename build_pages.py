"""Build the static demo. The target directory must be new or empty."""
import argparse
import json
import shutil
from pathlib import Path
from agent import PRACTICE
from rag import KnowledgeBase, TOPICS
from lab import METHODS
from coach import TOOLS
from course_model import ROOT

def build(target, package):
    if target.exists() and any(p.name != ".git" for p in target.iterdir()):
        raise SystemExit("Use an empty directory for the Pages build.")
    target.mkdir(parents=True,exist_ok=True)
    dest=target/"static"
    dest.mkdir()
    for name in ("app.js","compare.js","icons.css","style.css","compare.css",
                 "Tabler-LICENSE.txt","tabler-icons.woff2","kyoto.jpg","cat.jpg","lake.jpg","bridge.jpg"):
        shutil.copy2(ROOT/"static"/name,dest/name)
    js=dest/"app.js"
    js.write_text(js.read_text(encoding="utf-8").replace("图片发往当前服务处理，处理后不留存。","图片直接在浏览器内计算，页面不向服务器上传图片。").replace("或上传 8 MB","或选择 8 MB"),encoding="utf-8")
    s=(ROOT/"static/index.html").read_text(encoding="utf-8").replace('"/static/', '"./static/')
    s=s.replace('<script defer src="./static/app.js">','<script defer src="./review.js"></script>\n<script defer src="./browser.js"></script>\n<script defer src="./static/app.js">')
    s=s.replace("调整参数，拖动分隔线，对比处理前后的细节。","首次使用需加载图像组件，图片在浏览器内处理。")
    (target/"index.html").write_text(s,encoding="utf-8")
    (target/".nojekyll").touch()
    for name in ("browser.js","image-worker.js","review.js"):
        shutil.copy2(ROOT/"web"/name,target/name)
    doc=dict(methods=METHODS,sections=KnowledgeBase().sections,topics=TOPICS,practice=PRACTICE,tools=TOOLS)
    (target/"library.json").write_text(json.dumps(doc,ensure_ascii=False),encoding="utf-8")
    assert json.loads((package/"package.json").read_text(encoding="utf-8"))["version"]=="4.12.0-release.1"
    shutil.copy2(package/"dist/opencv.js",target/"opencv.js")
    shutil.copy2(package/"LICENSE",target/"OpenCV-LICENSE.txt")
    shutil.copy2(ROOT/"LICENSE",target/"LICENSE")
    shutil.copy2(ROOT/"NOTICE.md",target/"NOTICE.md")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("target",type=Path)
    p.add_argument("--package",type=Path,default=ROOT/"node_modules/@techstark/opencv-js")
    args=p.parse_args()
    build(args.target,args.package)
