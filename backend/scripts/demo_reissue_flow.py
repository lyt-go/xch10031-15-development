"""批量补签 + 成绩改判 + 排班核验 验收剧本。

对应业务场景：
  教官已收三人补签；志愿队拿着同一场演练的旧证明准备提交下一班；
  教官在等复核员确认周队员的更正，其余两人不涉及更正。

剧本步骤：
  1. 配好三人补签（登记批次、三人完成补签准备）
  2. 教官对周队员原成绩发起改判（合格 -> 不合格）
  3. 打开同一班排班：志愿队拿旧证明提交下一班，排班席现场核验
  4. 复核员把确认响应暂扣（改判不生效、不公示为生效成绩）
  5. 重新打开演练补签办理：其余两人签发补签，周队员条目挂起
  6. 另外两人各用补签结果发起新排班
  7. 核对：已用过的旧纸证 / 周队员待办 / 另两人的志愿值班证明

前置：后端已从干净 seed 启动（rm -rf runtime && ./run.sh）。
运行：.venv/bin/python scripts/demo_reissue_flow.py [base_url]
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
import urllib.error

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"

EXERCISE = "松岭林区突击扑火演练"
QUAL = "水泵操作"
ZHOU, QIAN, SUN = "周林生", "钱进山", "孙守林"
INSTRUCTOR, REVIEWER = "孙救火", "吴复核"
OLD_ZHOU, OLD_QIAN, OLD_SUN = "OLD-2026-0801", "OLD-2026-0802", "OLD-2026-0803"
TEAM, LEADER = "北山志愿护林队", "赵护林"

passed = 0


def call(method: str, path: str, payload: dict | None = None) -> dict:
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{BASE}{path}", data=body, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return {"ok": False, "message": f"HTTP {exc.code}: {exc.read().decode()[:200]}"}


def check(label: str, cond: bool, detail: str = "") -> None:
    global passed
    mark = "✔" if cond else "✘"
    print(f"  {mark} {label}" + (f" —— {detail}" if detail else ""))
    if not cond:
        raise SystemExit(f"验收失败：{label}")
    passed += 1


def step(title: str) -> None:
    print(f"\n【{title}】")


# ---------- 0. 前置状态 ----------
step("0. 前置：三份旧纸证有效，周队员旧证已被用于 SHIFT-2026-0901")
board = call("GET", "/api/reissue/board")
certs = {c["证明号"]: c for c in board["certs"]}
check("三份旧纸证均为有效", all(certs[no]["status"] == "有效" for no in (OLD_ZHOU, OLD_QIAN, OLD_SUN)))
used = [r for r in board["rosters"] if r["证明号"] == OLD_ZHOU and r["status"] == "已核验"]
check("周队员旧证已用于班次SHIFT-2026-0901", len(used) == 1,
      f"使用时成绩={used[0]['使用时成绩']}，排班责任={used[0]['排班责任']}")

# ---------- 1. 配好三人补签 ----------
step("1. 配好三人补签：登记批次并完成三人补签准备")
res = call("POST", "/api/reissue/batches", {"values": {
    "演练名称": EXERCISE, "资格项目": QUAL, "教官": INSTRUCTOR,
    "复核员": REVIEWER, "补签队员": f"{ZHOU}、{QIAN}、{SUN}",
    "备注说明": "三人旧纸证遗失，申请批量补签",
}})
check("批次登记成功", res["ok"], res["message"])
batch_id = res["entry"]["id"]
batch_no = res["entry"]["批次号"]
for member in (ZHOU, QIAN, SUN):
    res = call("POST", f"/api/reissue/batches/{batch_id}/prepare", {"member": member, "operator": INSTRUCTOR})
    check(f"{member}补签准备", res["ok"], res["message"])

# 非参演队员不得进入补签（补签只适用于参加该项目的队员）
res = call("POST", "/api/reissue/batches", {"values": {
    "演练名称": EXERCISE, "资格项目": QUAL, "教官": INSTRUCTOR,
    "复核员": REVIEWER, "补签队员": "外人甲",
}})
check("无成绩档案的队员不得补签", not res["ok"], res["message"])

# ---------- 2. 教官发起周队员成绩改判 ----------
step("2. 教官对周队员原成绩发起改判（合格 -> 不合格）")
res = call("POST", "/api/reissue/corrections", {"values": {
    "队员": ZHOU, "演练名称": EXERCISE, "资格项目": QUAL,
    "改判成绩": "不合格", "经办教官": INSTRUCTOR, "复核员": REVIEWER,
    "备注说明": "复核演练录像发现水泵连接超时，原成绩改判",
}})
check("改判单登记成功", res["ok"], res["message"])
corr_id = res["entry"]["id"]
corr_no = res["entry"]["改判单号"]
board = call("GET", "/api/reissue/board")
zhou_cert = next(c for c in board["certs"] if c["证明号"] == OLD_ZHOU)
check("周队员旧证转为改判待确认", zhou_cert["status"] == "改判待确认")
check("生效成绩仍是原成绩（未公示改判结果）", zhou_cert["成绩"] == "合格")

# ---------- 3. 打开同一班排班：旧证明提交下一班 ----------
step("3. 打开同一班排班：志愿队拿周队员旧证明提交下一班")
res = call("GET", "/api/reissue/verify?" + urllib.parse.urlencode({"cert_no": OLD_ZHOU, "member": ZHOU}))
check("排班席看得出旧证暂不可用于待班", not res["ok"], res["message"])
res = call("POST", "/api/reissue/rosters", {"values": {
    "班次编号": "SHIFT-2026-1205", "志愿队伍": TEAM, "队员": ZHOU,
    "证明号": OLD_ZHOU, "排班责任": LEADER, "班次日期": "2026-12-05",
}})
check("改判待确认期间旧证排班被拒收", not res["ok"], res["message"])
board = call("GET", "/api/reissue/board")
rejected = [r for r in board["rosters"] if r["班次编号"] == "SHIFT-2026-1205" and r["队员"] == ZHOU]
check("拒收记录留痕（证明号+排班责任）", len(rejected) == 1 and rejected[0]["status"] == "已拒收")

# ---------- 4. 复核员暂扣确认响应 ----------
step("4. 复核员把周队员改判的确认响应暂扣")
res = call("POST", f"/api/reissue/corrections/{corr_id}/review", {"decision": "暂扣", "operator": REVIEWER})
check("确认响应已暂扣", res["ok"], res["message"])
res = call("POST", f"/api/reissue/corrections/{corr_id}/finalize", {"decision": "签发", "operator": INSTRUCTOR})
check("暂扣期间教官不能签最终结果", not res["ok"], res["message"])
board = call("GET", "/api/reissue/board")
zhou_cert = next(c for c in board["certs"] if c["证明号"] == OLD_ZHOU)
check("暂扣后生效成绩仍未被改判结果取代", zhou_cert["成绩"] == "合格" and zhou_cert["status"] == "改判待确认")

# ---------- 5. 重新打开补签办理：其余两人签发，周队员挂起 ----------
step("5. 重新打开演练补签办理：其余两人签发，周队员条目挂起")
res = call("POST", f"/api/reissue/batches/{batch_id}/issue", {"member": ZHOU, "operator": INSTRUCTOR})
check("周队员补签签发被挂起", not res["ok"], res["message"])
new_certs = {}
for member in (QIAN, SUN):
    res = call("POST", f"/api/reissue/batches/{batch_id}/issue", {"member": member, "operator": INSTRUCTOR})
    check(f"{member}补签签发", res["ok"], res["message"])
board = call("GET", "/api/reissue/board")
batch = next(b for b in board["batches"] if b["id"] == batch_id)
check("批次状态为部分完成", batch["status"] == "部分完成")
for item in batch["items"]:
    if item["队员"] in (QIAN, SUN):
        new_certs[item["队员"]] = item["新证明号"]
check("周队员条目仍未签发", next(i for i in batch["items"] if i["队员"] == ZHOU)["状态"] != "已签发")
certs = {c["证明号"]: c for c in board["certs"]}
check("两人旧纸证已补签取代留档", certs[OLD_QIAN]["status"] == "已补签取代" and certs[OLD_SUN]["status"] == "已补签取代")
check("两人新证有效", all(certs[new_certs[m]]["status"] == "有效" for m in (QIAN, SUN)))

# ---------- 6. 另外两人各用补签结果发起新排班 ----------
step("6. 另外两人各用补签结果发起新排班")
for member, shift in ((QIAN, "SHIFT-2026-1205"), (SUN, "SHIFT-2026-1206")):
    res = call("POST", "/api/reissue/rosters", {"values": {
        "班次编号": shift, "志愿队伍": TEAM, "队员": member,
        "证明号": new_certs[member], "排班责任": LEADER, "班次日期": "2026-12-05",
    }})
    check(f"{member}凭新证{new_certs[member]}排班{shift}", res["ok"], res["message"])
res = call("POST", "/api/reissue/rosters", {"values": {
    "班次编号": "SHIFT-2026-1207", "志愿队伍": TEAM, "队员": QIAN,
    "证明号": OLD_QIAN, "排班责任": LEADER, "班次日期": "2026-12-05",
}})
check("已取代的旧纸证不能再排班", not res["ok"], res["message"])

# ---------- 7. 核对 ----------
step("7. 核对：旧纸证 / 周队员待办 / 另两人的值班证明")
trace = call("GET", f"/api/reissue/certs/{OLD_ZHOU}/trace")
check("旧纸证留档：证明号+改判待确认", trace["cert"]["证明号"] == OLD_ZHOU and trace["cert"]["status"] == "改判待确认")
used = [r for r in trace["rosters"] if r["status"] == "已核验"]
check("旧纸证使用记录：使用时成绩与排班责任可查",
      len(used) == 1 and used[0]["使用时成绩"] == "合格" and used[0]["排班责任"] == LEADER)
check("从原班次追到改判经办人",
      len(trace["corrections"]) == 1 and trace["corrections"][0]["经办教官"] == INSTRUCTOR
      and trace["corrections"][0]["复核员"] == REVIEWER and trace["corrections"][0]["status"] == "确认暂扣")

board = call("GET", "/api/reissue/board")
zhou_corr = next(c for c in board["corrections"] if c["队员"] == ZHOU)
zhou_item = next(i for b in board["batches"] if b["id"] == batch_id for i in b["items"] if i["队员"] == ZHOU)
check("周队员待办：改判单确认暂扣中", zhou_corr["status"] == "确认暂扣")
check("周队员待办：补签条目挂起未签发", zhou_item["状态"] == "已准备" and zhou_item["新证明号"] == "-")

for member in (QIAN, SUN):
    no = new_certs[member]
    trace = call("GET", f"/api/reissue/certs/{no}/trace")
    ok_roster = [r for r in trace["rosters"] if r["status"] == "已核验"]
    check(f"{member}值班证明{no}有效且已排班", trace["cert"]["status"] == "有效" and len(ok_roster) == 1,
          f"使用时成绩={ok_roster[0]['使用时成绩']}")

# 唯一约束：同一队员同一场次同一资格只有一份当前可用证明
certs = board["certs"]
for member in (ZHOU, QIAN, SUN):
    current = [c for c in certs if c["队员"] == member and c["演练名称"] == EXERCISE
               and c["资格项目"] == QUAL and c["status"] in ("有效", "改判待确认")]
    check(f"{member}同一资格当前证明唯一", len(current) == 1, current[0]["证明号"])

# ---------- 8. 复核员重新确认，教官签发：周队员改判生效 ----------
step("8. 复核员重新确认、教官签发：周队员改判（不合格）生效")
res = call("POST", f"/api/reissue/corrections/{corr_id}/review", {"decision": "确认", "operator": REVIEWER})
check("暂扣后可重新复核确认", res["ok"], res["message"])
res = call("POST", f"/api/reissue/corrections/{corr_id}/finalize", {"decision": "签发", "operator": INSTRUCTOR})
check("教官签发生效", res["ok"], res["message"])
board = call("GET", "/api/reissue/board")
certs = {c["证明号"]: c for c in board["certs"]}
check("周队员旧证已改判作废留档", certs[OLD_ZHOU]["status"] == "已改判作废")
check("改判不合格不补发新证", not any(
    c["队员"] == ZHOU and c["status"] in ("有效", "改判待确认") for c in certs.values()))
res = call("POST", f"/api/reissue/batches/{batch_id}/issue", {"member": ZHOU, "operator": INSTRUCTOR})
check("改判作废后周队员无法补签出证", not res["ok"], res["message"])
res = call("GET", "/api/reissue/verify?" + urllib.parse.urlencode({"cert_no": OLD_ZHOU, "member": ZHOU}))
check("作废旧证排班核验被拒", not res["ok"], res["message"])
trace = call("GET", f"/api/reissue/certs/{OLD_ZHOU}/trace")
check("作废旧证仍留使用班次与改判经办人",
      trace["corrections"][0]["status"] == "已生效" and trace["corrections"][0]["经办教官"] == INSTRUCTOR
      and any(r["班次编号"] == "SHIFT-2026-0901" for r in trace["rosters"]))

# ---------- 9. 钱进山改判合格->优秀：补发新证，原班次仍可追溯 ----------
step("9. 钱进山改判（合格->优秀）生效：补发新证，原班次追溯到仍有效证件")
qian_rei = new_certs[QIAN]
res = call("POST", "/api/reissue/corrections", {"values": {
    "队员": QIAN, "演练名称": EXERCISE, "资格项目": QUAL,
    "改判成绩": "优秀", "经办教官": INSTRUCTOR, "复核员": REVIEWER,
    "备注说明": "复核录像确认钱进山操作优于合格标准",
}})
check("钱进山改判单登记", res["ok"], res["message"])
qian_corr_id = res["entry"]["id"]
call("POST", f"/api/reissue/corrections/{qian_corr_id}/review", {"decision": "确认", "operator": REVIEWER})
res = call("POST", f"/api/reissue/corrections/{qian_corr_id}/finalize", {"decision": "签发", "operator": INSTRUCTOR})
check("改判合格生效并补发新证", res["ok"] and "CRT-" in res["message"], res["message"])
trace = call("GET", f"/api/reissue/certs/{qian_rei}/trace")
check("原补签证明已改判作废", trace["cert"]["status"] == "已改判作废")
chain = trace["superseded_by_chain"]
check("从原证明追到仍有效的新证", len(chain) == 1 and chain[0]["status"] == "有效" and chain[0]["成绩"] == "优秀",
      chain[0]["证明号"] if chain else "")
used = [r for r in trace["rosters"] if r["班次编号"] == "SHIFT-2026-1205"]
check("原班次保留使用时成绩与排班责任",
      len(used) == 1 and used[0]["使用时成绩"] == "合格" and used[0]["排班责任"] == LEADER)
check("从原班次追到改判经办人", trace["corrections"][0]["经办教官"] == INSTRUCTOR)
board = call("GET", "/api/reissue/board")
current = [c for c in board["certs"] if c["队员"] == QIAN and c["演练名称"] == EXERCISE
           and c["资格项目"] == QUAL and c["status"] in ("有效", "改判待确认")]
check("改判后钱进山当前证明仍唯一", len(current) == 1, current[0]["证明号"])

print(f"\n全部 {passed} 项核对通过。")
