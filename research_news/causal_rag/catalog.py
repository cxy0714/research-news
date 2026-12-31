"""Publish bibliographic metadata, page hits and reviewed example answers only."""
from __future__ import annotations

import argparse
import json
import re
from contextlib import closing
from pathlib import Path

from . import CACHE, ROOT, prepare_runtime
from .examples import REVIEWED
from .index import connect
from .public import preprints, publication, public_result, safe_title

TOPICS = [
    ("双重机器学习|交叉拟合|正交性|DML", "double machine learning|cross fitting|Neyman orthogonality",
     "双重机器学习为什么要交叉拟合？和正交性分别解决什么问题？"),
    ("分期实施|交错实施|平行趋势|双重差分|双向固定效应|DID|TWFE", "staggered adoption|parallel trends|two way fixed effects|difference in differences",
     "分期实施政策时，传统双向固定效应估计为什么可能有偏？"),
    ("双重稳健|倾向得分|重叠不足|正值性|极端权重|AIPW", "doubly robust|propensity score|positivity violation|limited overlap",
     "倾向得分接近零时，双重稳健估计还会遇到哪些问题？"),
    ("工具变量|弱工具|局部平均处理效应|LATE|IV", "instrumental variable|weak instruments|local average treatment effect",
     "弱工具变量会怎样影响因果效应的统计推断？"),
    ("断点回归|回归不连续|RDD", "regression discontinuity|discontinuity design",
     "断点回归在阈值附近识别因果效应，需要哪些条件？"),
    ("未测混杂|未观测混杂|负对照|近端因果", "negative control|unmeasured confounding|proximal causal inference",
     "在存在未测混杂时，负对照变量能起什么作用？"),
    ("网络干扰|溢出效应|外溢效应|干扰效应", "network interference|spillover effect|exposure mapping",
     "存在网络干扰时，怎样区分直接效应与溢出效应？"),
    ("中介分析|中介效应|间接效应", "mediation analysis|natural indirect effect|causal mediation",
     "因果中介分析中，自然直接效应和自然间接效应如何区分？"),
    ("异质性|条件平均处理效应|个体化|CATE", "heterogeneous treatment effect|conditional average treatment effect|individualized treatment",
     "条件平均处理效应和个体处理效应有什么区别？"),
    ("合成控制|合成对照", "synthetic control",
     "合成控制法如何构造没有接受处理时的反事实？"),
    ("敏感性分析|敏感度分析", "sensitivity analysis|sensitivity parameter",
     "观察性研究如何用敏感性分析评估未测混杂的影响？"),
    ("可迁移性|可推广性|外部效度|数据融合", "transportability|generalizability|external validity|data fusion",
     "将随机试验的结果推广到目标人群时，要考虑哪些识别假设？"),
    ("因果发现|有向无环图|结构因果|DAG", "causal discovery|directed acyclic graph|structural causal model", ""),
    ("部分识别|识别界限|识别集", "partial identification|sharp bounds|identified set", ""),
    ("逆概率加权|加权估计|IPW", "inverse probability weighting|inverse probability weighted", ""),
    ("影响函数|半参数效率|半参有效|EIF", "influence function|semiparametric efficiency", ""),
    ("生存分析|生存时间|删失", "survival analysis|censoring|survival time", ""),
    ("动态治疗|动态处理|最优策略|策略学习", "dynamic treatment regime|policy learning|optimal treatment", ""),
    ("随机试验|随机实验|随机对照试验|RCT", "randomized trial|randomized experiment|randomized controlled trial", ""),
    ("缺失数据|缺失值|非随机缺失|MNAR", "missing data|missing at random|missing not at random", ""),
    ("随机化推断|随机化检验|置换检验", "randomization inference|randomization test|permutation test", ""),
    ("处理效应|平均处理|平均因果效应|ATE|ATT", "average treatment effect|average causal effect", ""),
    ("潜在结果|反事实|可忽略性|可交换性", "potential outcomes|counterfactual|ignorability|exchangeability", ""),
    ("反向因果|孟德尔随机化", "Mendelian randomization|reverse causation", ""),
    ("目标试验|试验模拟", "target trial|trial emulation", ""),
    ("因果推断|因果关系", "causal inference|causal effect", ""),
]

ANSWERS = CACHE / "examples"
OUTPUT = ROOT / "docs/data/causal-library.json"


def generate_examples():
    """Explicit, owner-initiated batch. Never send visitor questions to this job."""
    import os

    prepare_runtime()
    os.environ.setdefault("SJTU_MAX_ATTEMPTS", "1")
    os.environ.setdefault("SJTU_TIMEOUT", "70")
    from .agent import Agent
    from .vectors import Encoder
    from research_news.llm.sjtu_client import SJTUClient

    bot = Agent(SJTUClient(), Encoder())
    ANSWERS.mkdir(exist_ok=True, parents=True)
    for n, (_, _, question) in enumerate(TOPICS):
        dest = ANSWERS / f"{n}.json"
        if not question or dest.exists():
            continue
        try:
            ans = public_result(bot.ask(question))
            if ans["claims"]:
                dest.write_text(json.dumps(dict(question=question, result=ans),
                                           ensure_ascii=False), encoding="utf-8")
            print(n, "verified references", len(ans["claims"]), flush=True)
        except Exception as exc:
            print(n, type(exc).__name__, flush=True)


def reviewed_examples(con, files, versions):
    """Only reviewed answers can be published, and only if the evidence still matches."""
    examples = []
    for topic, citations in REVIEWED.items():
        claims, sources = [], []
        for identifier, page, excerpt, text in citations:
            name = f"{identifier}.pdf"
            if name not in files:
                break
            sha, title = files[name]
            row = con.execute("""SELECT method FROM chunks
                                 WHERE sha=? AND page=? AND instr(body,?)>0 LIMIT 1""",
                              (sha, page, excerpt)).fetchone()
            if not row or len(excerpt) > 170 or "@" in excerpt:
                raise ValueError(f"Recheck evidence for {name} on page {page}: {excerpt}")
            sources.append(dict(id=sha, title=title, file=name, page=page,
                                quote=excerpt, method=row["method"]))
            claims.append(dict(text=text, citation=len(sources)))
        else:
            result = public_result(dict(claims=claims, sources=sources, gap=""), versions)
            examples.append(dict(topic=topic, question=TOPICS[topic][2], result=result))
    return examples


def catalog(con):
    papers = {}
    files = {}
    versions = preprints(con)
    for sha, path, title, pages in con.execute("SELECT sha,path,title,pages FROM docs WHERE pages>0 ORDER BY path"):
        name = Path(path).name
        link = publication(versions.get(sha, name), 1)
        if not link and not re.fullmatch(r"ocis-[\w.-]+\.pdf", name):
            continue
        # These PDFs have a journal template or author embedded as the title.
        if name == "10.1093_biomtc_ujag157.pdf":
            title = "Doubly Robust Proximal Causal Inference under Confounded Outcome-Dependent Sampling"
        if name == "2608.28324.pdf":
            title = "Response Propensity Estimation and Cross-Fitting"
        files[name] = sha, title
        papers[sha] = {"title": safe_title(title), "url": link.split("#")[0],
                       "pages": pages, "topics": {}}
    for n, (_, english, _) in enumerate(TOPICS):
        query = " OR ".join(f'"{term}"' for term in english.split("|"))
        # One matching page number per topic per paper, never its body.
        sql = """SELECT c.sha,c.page FROM fulltext JOIN chunks c ON fulltext.rowid=c.id
                 WHERE fulltext MATCH ? ORDER BY rank LIMIT 1800"""
        for sha, page in con.execute(sql, (query,)):
            if sha in papers:
                papers[sha]["topics"].setdefault(str(n), page)
    return {"topics": [[zh, en] for zh, en, _ in TOPICS],
            "papers": list(papers.values()), "examples": reviewed_examples(con, files, versions)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", action="store_true", help="Generate private drafts for review")
    args = parser.parse_args()
    if args.examples:
        generate_examples()
    with closing(connect()) as con:
        data = catalog(con)
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(len(data["papers"]), "public records,", len(data["examples"]), "examples")
