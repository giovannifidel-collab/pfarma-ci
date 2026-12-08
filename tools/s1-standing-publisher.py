"""Existing S1 wire format, one opaque stage per real mission.

No campaign TTL or mission count in this transport. The private receiver
independently verifies the live finite authorization and durable reservation
before executing. Public flags only deny transport; they never grant work.
"""
import base64
import json
import os
import re
import time
import urllib.request

REPO = "giovannifidel-collab/pfarma-ci"
BRANCH = "dot/s1-standing-relay-v1"
ROOT = "https://api.github.com/repos/" + REPO + "/"
PR, OWNER, BOT, REPO_ID = 1429, 305755860, 41898282, 1308677897
INBOX_HEAD = "e1ecac7d66c488893454f0a8c506bcfbd6265aa1"
FLAG = "dot-s1/standing/enabled.json"
STAGE = re.compile(r"dot-s1/([0-9a-f]{32})/stage-1\.json")
SHA = re.compile(r"[0-9a-f]{40}")


class Denied(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise Denied(reason)


def publish(api, event, head, run, attempt, now=time.time):
    ref = "refs/heads/" + BRANCH
    require(attempt == 1 and type(run) is int and run > 0 and SHA.fullmatch(head), "invalid_run")
    require(event["repository"]["full_name"] == REPO and event["repository"]["id"] == REPO_ID
            and event["ref"] == ref and event["sender"]["id"] == OWNER
            and event["after"] == head and event.get("forced") is False
            and event.get("created") is False and event.get("deleted") is False
            and len(event["commits"]) == 1 and event["commits"][0]["id"] == head, "untrusted_push")

    def read(path, rev):
        response = api(f"contents/{path}?ref={rev}")
        return json.loads(base64.b64decode(response["content"]))

    def guard():
        require(read(FLAG, BRANCH) == {"version":1,"enabled":True}, "transport_disabled")
        pull = api(f"pulls/{PR}")
        require(pull["draft"] is True and pull["state"] == "open" and pull["user"]["id"] == OWNER
                and pull["head"]["sha"] == INBOX_HEAD, "inbox_drift")

    commit = api("commits/" + head)
    files = commit.get("files", [])
    require(commit["sha"] == head and len(commit["parents"]) == 1
            and commit["parents"][0]["sha"] == event["before"] and len(files) == 1
            and files[0]["status"] == "added", "non_atomic_stage")
    match = STAGE.fullmatch(files[0]["filename"])
    require(match is not None, "invalid_path")
    nonce = match[1]
    inp = read(files[0]["filename"], head)
    require(type(inp) is dict and set(inp) == {"nonce","phase","expires","target_pr"}
            and inp["nonce"] == nonce and type(inp["phase"]) is int and inp["phase"] == 1
            and type(inp["target_pr"]) is int and inp["target_pr"] == PR
            and type(inp["expires"]) is int and now() < inp["expires"] <= now() + 600,
            "invalid_or_expired_stage")
    guard()
    claim = {"nonce":nonce,"phase":1,"run":run,"head":head,"target_pr":PR,"expires":inp["expires"]}
    # Create-only: GitHub requires file SHA to replace an existing claim. If a
    # claim exists after a crash, never republish without independent reconciliation.
    api(f"contents/dot-s1/{nonce}/claim-1.json", "PUT",
        {"branch":BRANCH,"message":"S1 durable relay claim",
         "content":base64.b64encode(json.dumps(claim,sort_keys=True).encode()).decode()})
    guard()
    require(now() < inp["expires"], "stage_expired_after_claim")
    comment = api(f"issues/{PR}/comments", "POST", {"body":f"HIVE-DOT-V3:{nonce}:1:{run}"})
    require(comment["user"]["id"] == BOT and comment["user"]["type"] == "Bot", "unverified_bot")
    return comment["id"]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


if __name__ == "__main__":
    opener = urllib.request.build_opener(NoRedirect())
    def github(path, method="GET", value=None):
        req = urllib.request.Request(ROOT + path, method=method,
            data=None if value is None else json.dumps(value).encode(),
            headers={"Authorization":"Bearer " + os.environ["GH_TOKEN"],
                     "Accept":"application/vnd.github+json","Content-Type":"application/json",
                     "User-Agent":"hive-s1-standing-relay"})
        with opener.open(req,timeout=12) as res:
            return json.load(res)
    with open(os.environ["GITHUB_EVENT_PATH"],encoding="utf-8") as handle:
        payload = json.load(handle)
    comment = publish(github,payload,os.environ["GITHUB_SHA"],int(os.environ["GITHUB_RUN_ID"]),
                      int(os.environ["GITHUB_RUN_ATTEMPT"]))
    print(f"S1_DOT_V3_PUBLISHER_RECEIPT phase=1 run={os.environ['GITHUB_RUN_ID']} comment={comment}")
