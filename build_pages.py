"""Build the static demo. The target directory must be new or empty."""
import argparse
import json
import shutil
import re
from hashlib import sha256
import markdown
from pathlib import Path
from agent import PRACTICE
from rag import KnowledgeBase, TOPICS
from lab import METHODS
from coach import TOOLS
from course_model import ROOT

REPO = "https://github.com/mathMing/raster-lab/blob/main/"
PUBLIC = "https://mathming.github.io/raster-lab/"


def build_article(target):
    blog = target / "blog"
    blog.mkdir()
    article = (ROOT / "docs/research.md").read_text(encoding="utf-8")
    html = markdown.markdown(article, extensions=["tables"])
    html = html.replace('href="' + PUBLIC, 'href="../')
    html = html.replace('href="experiment-notes.md"', 'href="' + REPO + 'docs/experiment-notes.md"')
    html = re.sub(r'href="\.\./([^"/]+\.(?:json|py|md))"', r'href="' + REPO + r'\1"', html)
    # Only two public screen captures are needed by the article.
    (target / "demo").mkdir()
    for name in ("evidence.png", "feedback.png"):
        shutil.copy2(ROOT / "demo" / name, target / "demo" / name)
    page = (ROOT / "docs/article.html").read_text(encoding="utf-8")
    (blog / "index.html").write_text(page.replace("<!--ARTICLE-->", html), encoding="utf-8")
    study = (ROOT / "STUDY.html").read_text(encoding="utf-8")
    study = study.replace('href="docs/research.md"', 'href="./blog/"')
    for f in ("study_cases.json", "study_eval.py"):
        study = study.replace('href="' + f + '"', 'href="' + REPO + f + '"')
    study = study.replace("<main>", '<main><p><a href="./">← 光栅实验室</a>　<a href="./blog/">技术博客</a></p>', 1)
    (target / "STUDY.html").write_text(study, encoding="utf-8")


def build(target, package):
    if target.exists() and any(p.name != ".git" for p in target.iterdir()):
        raise SystemExit("Use an empty directory for the Pages build.")
    target.mkdir(parents=True,exist_ok=True)
    dest=target/"static"
    dest.mkdir()
    for name in ("app.js","compare.js","icons.css","style.css","compare.css",
                 "reading.js","reading.css","predict.js","predict.css",
                 "Tabler-LICENSE.txt","tabler-icons.woff2","kyoto.jpg","cat.jpg","lake.jpg","bridge.jpg"):
        shutil.copy2(ROOT/"static"/name,dest/name)
    js=dest/"app.js"
    js.write_text(js.read_text(encoding="utf-8").replace("图片发往当前服务处理，处理后不留存。","图片直接在浏览器内计算，页面不向服务器上传图片。").replace("或上传 8 MB","或选择 8 MB"),encoding="utf-8")
    s=(ROOT/"static/index.html").read_text(encoding="utf-8").replace('"/static/', '"./static/')
    s=s.replace('<script defer src="./static/app.js">','<script defer src="./review.js"></script>\n<script defer src="./browser.js"></script>\n<script defer src="./static/app.js">')
    s=s.replace("调整参数，拖动分隔线，对比处理前后的细节。","首次使用需加载图像组件，图片在浏览器内处理。")
    s=s.replace('<button id="papers"', '<a href="./blog/">技术博客</a><a href="./STUDY.html">逐题对照</a><button id="papers"')
    s=s.replace('<title>光栅 ·', '<title>光栅实验室 v5 ·')
    (target/".nojekyll").touch()
    for name in ("browser.js","image-worker.js","review.js"):
        shutil.copy2(ROOT/"web"/name,target/name)
    doc=dict(methods=METHODS,sections=KnowledgeBase().sections,topics=TOPICS,practice=PRACTICE,tools=TOOLS)
    (target/"library.json").write_text(json.dumps(doc,ensure_ascii=False),encoding="utf-8")
    build_article(target)
    # Give each changed script and stylesheet a new cache key on Pages.
    def versioned(match):
        path = match.group(1)
        digest = sha256((target / path).read_bytes()).hexdigest()[:12]
        return '"./' + path + '?v=' + digest + '"'

    s = re.sub(r'"\./([a-zA-Z0-9_./-]+\.(?:css|js))"', versioned, s)
    (target/"index.html").write_text(s,encoding="utf-8")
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
