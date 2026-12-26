"""Ask the Data: retrieval (RAG) + DuckDB + optional local LLM (Ollama).

Numbers always come from DuckDB. The LLM only (a) writes SQL for questions that
have no vetted query and (b) phrases an explanation. An explanation containing a
number that is not in the query result or retrieved definitions is discarded.
"""
import os
import re

import numpy as np
import requests

from . import config, db

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
MATCH_THRESHOLD = {"MiniLM + FAISS": 0.60, "TF-IDF (fallback)": 0.55}

SUGGESTED = [
    "Which city loses the most money during night operations?",
    "Which hour band has the lowest contribution margin?",
    "Are free-delivery users ordering more?",
    "Why is night delivery unprofitable?",
    "Which stores should be reviewed?",
]


def _file_sql(prefix):
    return next(config.SQL_DIR.glob(f"{prefix}_*.sql")).read_text(encoding="utf-8")


def intents():
    """Vetted questions: example phrasings, the SQL to run, and how to summarise the rows."""
    return [
        {"examples": [SUGGESTED[0], "worst city for night margin", "which city is most negative per night order"],
         "sql": _file_sql("q07"),
         "say": lambda d: f"{d.city[0]} has the most negative margin per night order: Rs {d.cm_per_night_order[0]:,.2f} "
                          f"(total Rs {d.total_night_cm[0]:,.0f} since launch). By total rupees the largest loss is "
                          f"{d.loc[d.total_night_cm.idxmin(), 'city']} (Rs {d.total_night_cm.min():,.0f})."},
        {"examples": [SUGGESTED[1], "which time of day has the worst margin", "margin by hour band"],
         "sql": "SELECT hour_band, COUNT(*) AS orders, ROUND(AVG(contribution_margin), 2) AS cm_per_order\n"
                "FROM orders WHERE since_launch GROUP BY hour_band ORDER BY cm_per_order",
         "say": lambda d: f"{d.hour_band[0]} is lowest at Rs {d.cm_per_order[0]:,.2f} per order since launch."},
        {"examples": [SUGGESTED[2], "does free delivery increase night orders", "experiment lift", "treatment versus control"],
         "sql": _file_sql("q12"),
         "say": lambda d: f"Yes on average: {d.night_orders_per_user[0]} night orders per assigned user with free "
                          f"delivery against {d.night_orders_per_user[1]} in control, a lift of {d.lift_pct[0]}%. "
                          "The lift faded week by week; see Experiment Analysis."},
        {"examples": [SUGGESTED[3], "why do night orders lose money", "why are nights burning cash", "why are nights losing money",
                      "compare night and day contribution margin"],
         "sql": _file_sql("q06"),
         "say": lambda d: f"A night order earns Rs {d.net_revenue_per_order[0]} of net revenue, then pays "
                          f"Rs {d.rider_per_order[0]} rider, Rs {d.packaging_per_order[0]} packaging and "
                          f"Rs {d.night_store_per_order[0]} night store cost, leaving Rs {d.cm_per_order[0]}. "
                          f"A day order keeps Rs {d.cm_per_order[1]}."},
        {"examples": [SUGGESTED[4], "loss making stores", "which night stores lose money", "store ranking at night"],
         "sql": "WITH o AS (SELECT store_id, COUNT(*) AS night_orders, SUM(variable_cm) AS variable_cm\n"
                "           FROM orders WHERE since_launch AND is_night GROUP BY store_id),\n"
                "s AS (SELECT store_id, city, SUM(store_cost) AS store_cost FROM store_nights GROUP BY ALL)\n"
                "SELECT store_id, city, COALESCE(night_orders, 0) AS night_orders,\n"
                "       ROUND(COALESCE(variable_cm, 0) - store_cost, 0) AS night_cm\n"
                "FROM s LEFT JOIN o USING (store_id) WHERE COALESCE(variable_cm, 0) - store_cost < 0\n"
                "ORDER BY night_cm",
         "say": lambda d: f"{len(d)} night stores lose money at night. The largest losses are "
                          f"{', '.join(d.store_id.head(8))}."},
        {"examples": ["what share of orders since launch are night orders", "percentage of night orders"],
         "sql": _file_sql("q03"),
         "say": lambda d: f"{d.night_share_pct[0]}% of orders since launch are night orders "
                          f"({d.night_orders[0]:,} of {d.all_orders[0]:,})."},
        {"examples": ["how many duplicate order rows did you remove", "number of duplicates"],
         "sql": _file_sql("q10"),
         "say": lambda d: f"{d.duplicate_rows_removed[0]:,} duplicate order rows were removed."},
        {"examples": ["how many raw rows have timestamps stamped in UTC", "UTC timestamp rows"],
         "sql": _file_sql("q11"),
         "say": lambda d: f"{d.utc_rows[0]:,} raw rows have UTC timestamps."},
        {"examples": ["how many delivered orders are there", "total orders after cleaning"],
         "sql": _file_sql("q01"), "say": lambda d: f"{d.delivered_orders[0]:,} delivered orders after cleaning."},
        {"examples": ["net GMV by city", "which city has the highest GMV", "rank cities by sales"],
         "sql": _file_sql("q02"),
         "say": lambda d: "Net GMV since launch, ranked: " + "; ".join(
             f"{r.rank}. {r.city} Rs {r.net_gmv:,.0f}" for r in d.itertuples(index=False)) + "."},
        {"examples": ["average order value at night and day", "what is the AOV"], "sql": _file_sql("q04"),
         "say": lambda d: f"AOV is Rs {d.aov_gmv[0]} at night and Rs {d.aov_gmv[1]} in the day."},
        {"examples": ["on time delivery percentage", "are night deliveries late"], "sql": _file_sql("q05"),
         "say": lambda d: f"On-time is {d.on_time_pct[0]}% at night and {d.on_time_pct[1]}% in the day."},
        {"examples": ["night repeat rate", "do night customers come back"], "sql": _file_sql("q08"),
         "say": lambda d: f"{d.night_repeat_pct[0]}% of night customers ordered at night two or more times."},
        {"examples": ["refund rate night and day", "are refunds higher at night"], "sql": _file_sql("q09"),
         "say": lambda d: f"Refund rate is {d.refund_rate_pct[0]}% at night and {d.refund_rate_pct[1]}% in the day."},
    ]


def _normalise(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def doc_chunks():
    text = (config.DOCS_DIR / "business_definitions.md").read_text(encoding="utf-8")
    return [c.strip() for c in text.split("\n## ")[1:]]


class Retriever:
    """MiniLM embeddings in a FAISS index; TF-IDF if the model is not installed."""

    def __init__(self, texts):
        self.texts = texts
        try:
            if os.getenv("ZIPPTO_NO_EMBEDDINGS"):
                raise ImportError("disabled")
            import importlib
            faiss = importlib.import_module("faiss")
            SentenceTransformer = importlib.import_module("sentence_transformers").SentenceTransformer
            self.model = SentenceTransformer("all-MiniLM-L6-v2")
            vectors = self.model.encode(texts, normalize_embeddings=True).astype("float32")
            self.index = faiss.IndexFlatIP(vectors.shape[1])
            self.index.add(vectors)
            self.backend = "MiniLM + FAISS"
        except Exception:  # not installed, or model cannot be downloaded
            from sklearn.feature_extraction.text import TfidfVectorizer
            self.vectorizer = TfidfVectorizer(stop_words="english", sublinear_tf=True)
            self.matrix = self.vectorizer.fit_transform(texts)
            self.backend = "TF-IDF (fallback)"

    def search(self, query, k=3):
        if self.backend == "MiniLM + FAISS":
            q = self.model.encode([query], normalize_embeddings=True).astype("float32")
            scores, ids = self.index.search(q, min(k, len(self.texts)))
            return [(int(i), float(s)) for i, s in zip(ids[0], scores[0])]
        from sklearn.metrics.pairwise import cosine_similarity
        sims = cosine_similarity(self.vectorizer.transform([query]), self.matrix).ravel()
        return [(int(i), float(sims[i])) for i in np.argsort(sims)[::-1][:k]]


def ollama_available():
    try:
        return requests.get(f"{OLLAMA_URL}/api/tags", timeout=1.5).ok
    except requests.RequestException:
        return False


def ollama_generate(prompt):
    r = requests.post(f"{OLLAMA_URL}/api/generate", timeout=120,
                      json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False, "options": {"temperature": 0}})
    r.raise_for_status()
    return r.json()["response"].strip()


def safe_sql(sql):
    """Allow exactly one read-only SELECT / WITH statement."""
    sql = re.sub(r"^```(?:sql)?|```$", "", sql.strip(), flags=re.I).strip().rstrip(";")
    body = re.sub(r"--[^\n]*", "", sql).strip()
    if ";" in body or not re.match(r"(?i)^(select|with)\b", body):
        raise ValueError("Only a single SELECT query is allowed.")
    return sql


def numbers_supported(answer, evidence):
    """True if every number in the answer also appears in the evidence text."""
    def nums(text):
        return {round(float(x), 2) for x in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))}
    return nums(answer) <= nums(evidence)


class Assistant:
    def __init__(self, tables):
        # A private connection with file and network access switched off
        self.con = db.connect({k: tables[k] for k in ["orders", "store_nights", "stores", "customers", "raw_orders"]})
        self.con.execute("SET enable_external_access = false")
        self.con.execute("SET lock_configuration = true")
        self.intents = intents()
        self.examples = [(i, e) for i, intent in enumerate(self.intents) for e in intent["examples"]]
        self.matcher = Retriever([e for _, e in self.examples])
        self.docs = Retriever(doc_chunks())

    def schema(self):
        cols = self.con.execute("SELECT table_name, string_agg(column_name || ' ' || data_type, ', ') "
                                "FROM information_schema.columns GROUP BY table_name").fetchall()
        return "\n".join(f"{t}({c})" for t, c in cols)

    def match(self, question):
        # The 12 official questions always go to their own query, whatever the retrieval backend
        for path in db.question_files():
            if _normalise(question) == _normalise(db.question_text(path)):
                sql = path.read_text(encoding="utf-8")
                return next(i for i in self.intents if i["sql"] == sql), 1.0
        i, score = self.matcher.search(question, 1)[0]
        return (self.intents[self.examples[i][0]] if score >= MATCH_THRESHOLD[self.matcher.backend] else None), score

    def ask(self, question, use_llm=True):
        context = [self.docs.texts[i] for i, s in self.docs.search(question, 3) if s > 0]
        llm = use_llm and ollama_available()
        intent, score = self.match(question)
        out = {"sql": None, "data": None, "context": context, "backend": self.docs.backend, "llm_used": False,
               "match_score": score}
        try:
            if intent:
                out["sql"], source = intent["sql"], "vetted query"
            elif llm:
                prompt = ("Write one DuckDB SELECT query that answers the question. Return SQL only.\n"
                          f"Tables:\n{self.schema()}\nRules:\n" + "\n".join(context) +
                          f"\nQuestion: {question}\nSQL:")
                out["sql"], source = safe_sql(ollama_generate(prompt)), "LLM-written query, please check the SQL"
                out["llm_used"] = True
            else:
                out["answer"] = ("I have no vetted query for that question. Try a suggested question, or run Ollama "
                                 "locally so the assistant can write SQL.")
                out["source"] = "no query run"
                return out
            out["data"] = self.con.execute(out["sql"]).df()
        except Exception as error:
            out["answer"] = f"The query could not be run: {error}"
            out["source"] = "error"
            return out
        answer = intent["say"](out["data"]) if intent and len(out["data"]) else "Result shown below."
        if llm:
            evidence = out["data"].head(30).to_string(index=False) + "\n" + "\n".join(context)
            try:
                text = ollama_generate("Answer in at most 3 sentences using ONLY the evidence. Do not calculate "
                                       f"new numbers.\nEvidence:\n{evidence}\nVerified summary: {answer}\n"
                                       f"Question: {question}\nAnswer:")
                if numbers_supported(text, evidence + answer + question):
                    answer, out["llm_used"] = text, True
            except requests.RequestException:
                pass
        out["answer"], out["source"] = answer, source
        return out