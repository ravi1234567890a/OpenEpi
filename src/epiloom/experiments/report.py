"""A written record of a saved experiment, in Markdown."""

from __future__ import annotations

import json


def _n(x, digits=3) -> str:
    if x is None:
        return "–"
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:.{digits}g}"
    return str(x)


def _table(head, rows) -> list[str]:
    esc = [[str(c).replace("|", "\\|") for c in r] for r in rows]
    return ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head),
            *("| " + " | ".join(r) + " |" for r in esc), ""]


def markdown(e: dict) -> str:
    r = e["result"]
    out = [f"# {e['name']}", ""]
    if e["notes"]:
        out += [e["notes"], ""]
    out += ["> **Simulated.** These numbers follow from the model's assumptions. They are not "
            "evidence about a real outbreak." if r["simulated"] else
            "> **Based on real data.** The conclusions also depend on the model's assumptions.", ""]
    if "dataset" in r:
        d = r["dataset"]
        out += ["## Data", "", f"{d['name']}. {d['citation']}", "", d["notes"], ""]
    out += ["## Results", ""]
    if e["kind"] == "simulate":
        a, t = r["analysis"], r["totals"]
        out += _table(["Quantity", "Value"], [
            ["R0", _n(a["r0"])], ["Early doubling time (days)", _n(a["doubling_time"])],
            ["Total infections", _n(t["infections"])], ["Attack rate", f"{t['attack_rate']:.1%}"],
            ["Peak day", _n(t["peak_day"])], ["New cases on the peak day", _n(t["peak_new_cases"])]])
        if "stochastic" in r:
            s = r["stochastic"]
            out += [f"In {s['died_out']:.0%} of {s['runs']} random runs the outbreak stayed below a "
                    "tenth of the size the equations predict.", ""]
    elif e["kind"] == "fit":
        post = r.get("posterior")
        prof = {p["name"]: p for p in r["profiles"]}
        rows = []
        for k, v in r["estimates"].items():
            p, b = prof.get(k), post["summary"].get(k) if post else None
            rows.append([k, _n(v), f"{_n(p['low'])} to {_n(p['high'])}" if p else "–",
                         f"{_n(b['median'])} ({_n(b['low'])} to {_n(b['high'])})" if b else "–",
                         _n(b["rhat"], 4) if b else "–"])
        out += _table(["Quantity", "Best fit", "95% profile interval",
                       "Posterior median (95% interval)", "R-hat"], rows)
        line = f"R0 is {_n(r['r0'])} at the best fit"
        if post:
            line += f"; posterior median {_n(post['r0']['median'])}, 95% interval " \
                    f"{_n(post['r0']['low'])} to {_n(post['r0']['high'])}"
        out += [line + ".", "", f"AICc {_n(r['aicc'], 5)}, BIC {_n(r['bic'], 5)}, "
                f"RMSE {_n(r['rmse'])}.", ""]
        out += [f"- **Caution:** {w}" for w in r["warnings"]] + ([""] if r["warnings"] else [])
    elif e["kind"] == "network":
        a = sorted(r["attack_rate"]["network"])
        out += _table(["Quantity", "Network", "Well mixed"], [
            ["R0", _n(r["r0"]["network"]), _n(r["r0"]["well_mixed"])],
            ["Attack rate (median run)", f"{a[len(a) // 2]:.1%}",
             f"{r['attack_rate']['well_mixed']:.1%}"]])
    elif e["kind"] == "forecast":
        out += _table(["Method", "WIS", "Relative to persistence", "50% coverage", "95% coverage"],
                      [[s["method"], _n(s["wis"]), _n(s["relative_wis"]), f"{s['cover50']:.0%}",
                        f"{s['cover95']:.0%}"] for s in r["scores"]])
        out += ["WIS is the weighted interval score; lower is better.", ""]
    elif e["kind"] == "population":
        t = r["totals"]
        out += _table(["Quantity", "Value"], [
            ["Disease", r["disease"]["name"]], ["People", _n(t["people"])],
            ["Ever infected", f"{t['attack_rate']:.1%}"], ["Deaths", _n(t["deaths"])],
            ["Deaths per 100,000", _n(t["deaths_per_100k"])], ["Peak day", _n(t["peak_day"])],
            ["R0 asked for", _n(r["calibration"]["intended_r0"])],
            ["R0 measured in this population", _n(r["calibration"]["measured_r0"])]])
        if r.get("note"):
            out += [r["note"], ""]
    elif e["kind"] == "pandemic":
        t = r["totals"]
        out += _table(["Quantity", "Value"], [
            ["Disease", r["disease"]["name"]], ["Deaths", _n(t["deaths"])],
            ["Infections", _n(t["infections"])],
            ["Infections per person", _n(t["infections_per_person"])],
            ["Countries reached", _n(t["countries_reached"])], ["Peak day", _n(t["peak_day"])],
            ["R0 (average definition)", _n(t["r0_average"])],
            ["R0 (eigenvalue definition)", _n(t["r0_eigenvalue"])]])
        out += _table(["Country", "Deaths"], [[w["name"], _n(w["deaths"])] for w in r["worst"][:8]])
    elif e["kind"] == "scenarios":
        out += [f"{r['disease']['name']} in {r['country_name']}, {r['samples']} draws of the uncertain "
                "inputs. Every scenario uses the same draws as the baseline, so the differences "
                "below are not blurred by unrelated uncertainty. Ranges are the median with the "
                "95% interval of the draws.", ""]
        def rng(d):
            return f"{_n(d['median'])} ({_n(d['lo'])} to {_n(d['hi'])})"
        out += _table(["Scenario", "Infections", "Deaths", "Peak hospital demand"],
                      [[s["name"], rng(s["summary"]["infections"]), rng(s["summary"]["deaths"]),
                        rng(s["summary"]["peak_hospital"])] for s in r["scenarios"]])
        rows = [[s["name"], rng(s["versus_baseline"]["deaths_averted"]),
                 f"{s['versus_baseline']['deaths_averted']['probability_positive']:.0%}"]
                for s in r["scenarios"] if "versus_baseline" in s]
        if rows:
            out += _table(["Scenario", "Deaths averted vs baseline", "Share of draws with a benefit"], rows)
        if r.get("capacity"):
            out += [f"Hospital capacity {_n(r['capacity'])} beds. " + "; ".join(
                f"{s['name']}: demand exceeds it in {s['probability_capacity_exceeded']:.0%} of draws"
                for s in r["scenarios"]) + ".", ""]
        out += [f"**Assumption:** {r['assumptions']['note']}", ""]
    elif e["kind"] == "rt":
        k = max(range(len(r["median"])), key=lambda i: r["median"][i])
        out += [f"R was highest in the window ending {r['dates'][k]}: {_n(r['median'][k])} "
                f"(95% interval {_n(r['low'][k])} to {_n(r['high'][k])}).", ""]
    env = ", ".join(f"{k} {v}" for k, v in e["environment"].items())
    out += ["## Reproducing this", "", f"Run on {e['created'][:10]} with {env}. "
            f"Result fingerprint `{e['fingerprint'][:16]}`.", "",
            "```json", json.dumps({"kind": e["kind"], "spec": e["spec"]}, indent=2), "```", ""]
    return "\n".join(out)
