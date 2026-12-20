"""Meko-backed memory. The index contains references, never a shadow signal store."""

import base64
import gzip
import hashlib
import json
import os
import time
import threading
import uuid
from collections import Counter
from functools import partial

from .mcp import MCP, upload_playbook
from .memory import Memory, query_for, LABEL


def compact(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def signal_text(signal, run):
    return f"Relay {run} {signal['account']} {LABEL[signal['code']]} | {compact(signal)}"


def incident_text(p):
    return f"Relay confirmed {p['id']} {p['title']} {p['confirmed']} | {query_for(p['sequence'])} | {p['summary']}"


def results(reply):
    hits = reply.get("results")
    if not isinstance(hits, list):
        raise RuntimeError("Malformed Meko search response")
    return hits


def memory_text(row):
    text = row.get("data", row.get("memory", row.get("chunk_text", "")))
    if isinstance(text, dict):
        text = text.get("memory", text.get("text", ""))
    return text.strip()


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


class MekoMemory(Memory):
    def __init__(self, client=None, provision=False, resume=None):
        super().__init__()
        self.backend = "Meko MCP"
        self.client = client or MCP()
        self.run = resume or uuid.uuid4().hex[:12]
        self.lock = threading.Lock()
        self.sessions, self.fingerprints, self.counts = {}, {}, Counter()
        self.packs = {role: os.environ.get(f"MEKO_{role.upper()}_ID") for role in ("signals", "patterns")}
        if provision:
            self.provision()
        if not all(self.packs.values()) or len(set(self.packs.values())) != 2:
            raise ValueError("Set distinct MEKO_SIGNALS_ID and MEKO_PATTERNS_ID or use --provision")
        print(f"Meko run {self.run}. Datapacks {self.packs}", flush=True)
        self.load_policy()
        self.pending = {}
        if resume:
            for role in ("patterns", "signals"):
                for page in self.promoted_pages(role, "Audit", False):
                    for row in page:
                        self.pending[role, digest(memory_text(row))] = row["id"]
        self.seed_library()
        self.completed = {}
        if resume:
            self.completed = {digest(memory_text(r)): r["id"]
                              for page in self.promoted_pages("signals", "Audit") for r in page}

    def provision(self):
        cid = uuid.uuid4().hex
        rows = self.client.call("datapack_list", conversation_id=cid)
        if isinstance(rows, dict):
            rows = rows["datapacks"]
        for role, pack in self.packs.items():
            if pack:
                continue
            name = "relay-ato-" + role
            match = next((r for r in rows if r.get("datapack_name", r.get("name")) == name
                          and r.get("grant", "owner") == "owner"), None)
            if not match:
                match = self.client.call("datapack_create", name=name, conversation_id=cid)
            self.packs[role] = match["datapack_id"]

    def call(self, role, agent, tool, **kwargs):
        pack = self.packs[role]
        actor = "relay-" + agent.lower()
        key = f"{role}-{actor}"
        with self.lock:
            if key not in self.sessions:
                reply = self.client.call("conversation_create", agent_id=actor, datapack_id=pack,
                                         title=f"Relay {self.run} · {role} · {agent}",
                                         session_id=f"{self.run}-{key}")
                self.sessions[key] = reply.get("id") or reply["conversation_id"]
            self.counts[tool] += 1
        return self.client.call(tool, agent_id=actor, datapack_id=pack,
                                conversation_id=self.sessions[key], **kwargs)

    def load_policy(self):
        call = partial(self.call, "patterns", "Policy")
        title = f"Relay {self.rules['id']} account takeover risk playbook"
        body = title + " | " + compact(self.rules)
        upload_playbook(call, body)
        for _ in range(5):
            hits = results(call("knowledgebase_search", query=title, limit=8))
            for row in hits:
                # Pin the reviewed revision and reject partial or modified policy.
                if body in memory_text(row):
                    self.rules = json.loads(body_from_hit(row, title))
                    self.policy_ref = dict(query=title, document=row["document_id"], chunk=row.get("id"),
                                           sha256=digest(body), candidates=[r.get("id") for r in hits])
                    return
            time.sleep(1)
        raise RuntimeError("Reviewed playbook could not be retrieved intact")

    def promoted_pages(self, role, agent, promoted=True):
        page = 1
        while True:
            reply = self.call(role, agent, "memory_get_all", promoted=promoted, page=page, page_size=100)
            yield reply["promoted_memories" if promoted else "memories"]
            if page >= reply.get("total_pages", 1):
                return
            page += 1

    def publish(self, role, agent, text):
        ref = self.pending.get((role, digest(text)))
        if not ref:
            reply = self.call(role, agent, "memory_add", text=text)
            added = results(reply)
            if len(added) != 1 or added[0].get("memory", text) != text:
                raise RuntimeError("Expected one verbatim memory")
            ref = added[0]["id"]
        for wait in (0, 1, 2, 4):
            if wait:
                time.sleep(wait)
            promoted = self.call(role, agent, "memory_promote", memory_ids=[ref])
            if ref in promoted.get("inserted_ids", []) + promoted.get("updated_ids", []):
                return ref
            if ref not in promoted.get("not_found_ids", []):
                break
        for page in self.promoted_pages(role, agent):
            if any(memory_text(row) == text and row["id"] == ref for row in page):
                return ref
        raise RuntimeError(f"Could not confirm collective memory promotion of {ref}")

    def seed_library(self):
        existing = {memory_text(row): row["id"] for page in self.promoted_pages("patterns", "Reviewer")
                    for row in page}
        self.library_ids = {}
        for p in self.library:
            text = incident_text(p)
            self.library_ids[p["id"]] = existing.get(text) or self.publish("patterns", "Reviewer", text)

    def put(self, signal):
        text = signal_text(signal, self.run)
        ref = self.completed.get(digest(text)) or self.publish("signals", signal["agent"], text)
        self.fingerprints[ref] = digest(text)
        if len(self.fingerprints) % 25 == 0:
            print(f"Published {len(self.fingerprints)} signals", flush=True)
        return ref

    def read(self, event, ids):
        query = f"Relay {self.run} {event['account']}"
        hits = results(self.call("signals", event["agent"], "knowledgebase_search", query=query, limit=12))
        expected = {self.fingerprints[ref]: ref for ref in ids}
        found = {}
        audit = dict(method="knowledgebase_search", query=query, candidates=[r.get("id") for r in hits],
                     hits=ids, pages=0)

        def collect(rows):
            for row in rows:
                text = memory_text(row)
                ref = expected.get(digest(text))
                if ref:
                    found[ref] = json.loads(text.split(" | ", 1)[1])

        collect(hits)
        # Search is ranked and can lag. Never turn missing context into a low score.
        if len(found) < len(ids):
            audit["method"] += " + memory_get_all(promoted)"
            for page in self.promoted_pages("signals", event["agent"]):
                audit["pages"] += 1
                collect(page)
                if len(found) == len(ids):
                    break
        if len(found) < len(ids):
            raise RuntimeError(f"Cannot retrieve the complete signal window for {event['id']}")
        return [found[ref] for ref in ids], audit

    def search(self, codes, agent):
        query = "Relay confirmed | " + query_for(codes)
        rows = results(self.call("patterns", agent, "knowledgebase_search", query=query, limit=8))
        # Only the curated fixtures are trusted. The hybrid search order is Meko's.
        hits = []
        for row in rows:
            for p in self.library:
                if incident_text(p) == memory_text(row):
                    hits.append(dict(id=p["id"], memory=self.library_ids[p["id"]], chunk=row.get("id"),
                                     score=row.get("rerank_score", row.get("score")),
                                     distance=row.get("distance"), match_type=row.get("match_type")))
        return dict(method="knowledgebase_search", query=query, hits=hits[:3],
                    candidates=[r.get("id") for r in rows])

    def archive(self, report):
        data = gzip.compress(compact(report).encode(), mtime=0)
        response = self.call("signals", "Audit", "artifact_put", filename=f"relay-{self.run}.json.gz",
                             content_type="application/gzip", content_base64=base64.b64encode(data).decode())
        if response["content_hash"] != hashlib.sha256(data).hexdigest():
            raise RuntimeError("Meko artifact hash mismatch")
        return response["content_hash"]


def body_from_hit(row, title):
    return memory_text(row).split(title + " | ", 1)[1]
