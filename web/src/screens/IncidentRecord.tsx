// An incident record (the summary's JSON, prompts/summarize/incident.md) in plain words, for a person checking it.
// All code, no model: every line is one part of the record reworded, and carries its place in the JSON
// (data-path), so a correction can point back at the field it is about. The JSON stays the record; this is a view.

type J = any;   // the record's shape is the prompt's; read defensively, since a model wrote it

const WHY: Record<string, string> = { feed_absent: "no such record was provided", field_empty: "left blank",
  not_recorded: "not in the records" };
const isGap = (v: J) => v && typeof v === "object" && !Array.isArray(v) && "why" in v && v.value == null;
const word = (v: J): string => v == null ? "not given" : isGap(v) ? WHY[v.why] || String(v.why)
  : typeof v === "object" && "value" in v ? word(v.value) : Array.isArray(v) ? v.map(word).join(", ") : String(v);
const list = (v: J): J[] => Array.isArray(v) ? v : [];

export const isIncidentRecord = (v: J) => !!v && typeof v === "object" && "timeline" in v && "narrative" in v
  && "sources" in v;

// A time as the reader wants it: the clock time, and the day when it is not the incident's first day.
function clock(at: J, day: string): string {
  if (typeof at !== "string" || at.length < 16) return word(at);
  const d = at.slice(0, 10), t = at.slice(11, 16);
  if (d === day) return t;
  const m = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][Number(at.slice(5, 7)) - 1];
  return `${m} ${Number(at.slice(8, 10))}, ${t}`;
}

// The sources a line came from: a small link that opens the citation keys.
function Src({ cite }: { cite: J }) {
  const c = list(cite);
  if (!c.length) return null;
  return <details className="irsrc"><summary aria-label="source" /><span className="muted">{c.join(" · ")}</span></details>;
}

function Line({ path, cite, children }: { path: string; cite?: J; children: React.ReactNode }) {
  return <li data-path={path}><span>{children}</span> <Src cite={cite} /></li>;
}

function Section({ title, items }: { title: string; items: React.ReactNode[] }) {
  if (!items.length) return null;
  return <section className="irsec"><h4>{title}</h4><ul>{items}</ul></section>;
}

const q = (s: J) => typeof s === "string" && s ? <>“{s}”</> : word(s);

// Every gap in the record, with what it is about, for "What the records don't say".
function gaps(r: J): { path: string; about: string; why: string }[] {
  const out: { path: string; about: string; why: string }[] = [];
  const name = (sec: string, x: J, i: number) =>
    x?.name || x?.named_as || x?.what || x?.subject || x?.stated || x?.field
    || (sec === "severity_changes" ? `the severity change ${i + 1}` : `${sec.replace(/_/g, " ")} ${i + 1}`);
  const walk = (v: J, path: string[], about: string) => {
    if (isGap(v)) { out.push({ path: path.join("."), about, why: WHY[v.why] || v.why }); return; }
    if (Array.isArray(v)) v.forEach((x, i) => walk(x, [...path, String(i)], path.length === 1 ? String(name(path[0], x, i)) : about));
    else if (v && typeof v === "object") for (const [k, x] of Object.entries(v)) {
      const field = k.replace(/_/g, " ");
      walk(x, [...path, k], about ? `${about}: ${field}` : field);
    }
  };
  for (const [k, v] of Object.entries(r || {})) if (k !== "narrative") walk(v, [k], Array.isArray(v) ? "" : k.replace(/_/g, " "));
  return out;
}

export function IncidentRecord({ record: r }: { record: J }) {
  const day = String(list(r.timeline)[0]?.at || list(r.signals)[0]?.at || "").slice(0, 10);
  const t = (at: J) => clock(at, day);
  const by = (who: J) => who && !isGap(who) ? ` (${word(who)})` : "";
  const c = r.cause || {}, z = r.closure || {};
  const missing = gaps(r);
  return (
    <div className="ir">
      <section className="irsec"><h4>What happened</h4><p data-path="narrative">{word(r.narrative)}</p></section>

      <Section title="How it started" items={list(r.signals).map((s: J, i: number) => (
        <Line key={i} path={`signals.${i}`} cite={s.cite}>
          {t(s.at)} · <strong>{word(s.entity)}</strong>: {s.metric != null
            ? <>{word(s.metric)} at {word(s.value)}{s.unit && !isGap(s.unit) ? s.unit : ""}{s.threshold != null ? <> (threshold {word(s.threshold)}{s.unit && !isGap(s.unit) ? s.unit : ""})</> : null}</>
            : word(s.title)}{s.severity ? <>, {word(s.severity)}</> : null} — raised by {word(s.raised_by)}
        </Line>))} />

      <Section title="Who and what was affected" items={list(r.impact).map((x: J, i: number) => (
        <Line key={i} path={`impact.${i}`} cite={x.cite}>{t(x.at)} · <strong>{word(x.who)}</strong>: {word(x.what)}{by(x.stated_by)}</Line>))} />

      <Section title="Severity" items={list(r.severity_changes).map((x: J, i: number) => (
        <Line key={i} path={`severity_changes.${i}`} cite={x.cite}>
          {t(x.at)} · {word(x.by)} changed it from {word(x.from)} to {word(x.to)}{x.label && !isGap(x.label) ? ` (${word(x.label)})` : ""}. Reason: {word(x.reason)}.
        </Line>))} />

      <Section title="Who was involved" items={list(r.people).map((p: J, i: number) => (
        <Line key={i} path={`people.${i}`} cite={[...list(p.role_cite), ...list(p.joined_cite)]}>
          <strong>{word(p.name)}</strong> — role: {word(p.role)}; joined {t(p.joined_at)}{p.brought_in
            ? <>; brought in by {word(p.brought_in.by)} ({word(p.brought_in.how).replace(/_/g, " ")}) at {t(p.brought_in.at)}</> : null}
        </Line>))} />

      <Section title="What they ruled out" items={list(r.ruled_out).map((x: J, i: number) => (
        <Line key={i} path={`ruled_out.${i}`} cite={x.cite}><strong>{word(x.subject)}</strong>, by {word(x.by)}: {q(x.reason_quoted)}</Line>))} />

      <Section title="What they chose not to do" items={list(r.rejected).map((x: J, i: number) => (
        <Line key={i} path={`rejected.${i}`} cite={x.cite}><strong>{word(x.what)}</strong>, by {word(x.by)}: {q(x.reason_quoted)}</Line>))} />

      <Section title="What they did" items={list(r.performed).map((x: J, i: number) => (
        <Line key={i} path={`performed.${i}`} cite={x.cite}>
          {t(x.at)} · <strong>{word(x.what)}</strong> — decided by {word(x.decided_by)}, done by {word(x.carried_out_by)}
        </Line>))} />

      <Section title="Tools and access" items={list(r.tools_and_access).map((x: J, i: number) => (
        <Line key={i} path={`tools_and_access.${i}`} cite={x.cite}>
          <strong>{word(x.named_as)}</strong>, used by {word(x.by)} for {word(x.used_for)}. Access needed: {word(x.access_required)}.
        </Line>))} />

      <Section title="Rules people stated" items={list(r.constraints).map((x: J, i: number) => (
        <Line key={i} path={`constraints.${i}`} cite={x.cite}>{q(x.stated)}{by(x.by)}</Line>))} />

      <Section title="What they waited for" items={list(r.waits).map((x: J, i: number) => (
        <Line key={i} path={`waits.${i}`} cite={x.cite}>{word(x.awaited)}, from {word(x.from)}</Line>))} />

      <Section title="Written procedures mentioned" items={list(r.procedures).map((x: J, i: number) => (
        <Line key={i} path={`procedures.${i}`} cite={x.cite}>
          <strong>{word(x.named)}</strong>: {word(x.said_about_it)} — {x.followed === true ? "followed" : x.followed === false ? "not followed" : word(x.followed)}
        </Line>))} />

      <Section title="The cause" items={[
        <Line key="c" path="cause" cite={c.cite}>{q(c.stated)}{by(c.by)}{c.at ? <>, at {t(c.at)}</> : null}</Line>,
        <Line key="f" path="cause.ticket_cause_field">The ticket's cause field: {word(c.ticket_cause_field)}</Line>]} />

      <Section title="How it ended" items={[
        <Line key="r" path="closure.resolved_at" cite={z.cite}>Resolved {t(z.resolved_at)}{by(z.resolved_by)}; closed {t(z.closed_at)}{by(z.closed_by)}. Close code: {word(z.close_code)}.</Line>,
        ...(z.close_notes && !isGap(z.close_notes) ? [<Line key="n" path="closure.close_notes">Close notes: {word(z.close_notes)}</Line>] : []),
        ...(list(z.problem_records).length || list(z.change_records).length ? [<Line key="p" path="closure.problem_records">
          Problem records: {list(z.problem_records).join(", ") || "none"}; change records: {list(z.change_records).join(", ") || "none"}.</Line>] : []),
        ...list(z.left_open).map((x: J, i: number) => <Line key={`o${i}`} path={`closure.left_open.${i}`} cite={x.cite}>
          Left open: {word(x.what)}{by(x.owner)}</Line>)]} />

      <Section title="Where the records disagree" items={list(r.conflicts).map((x: J, i: number) => (
        <Line key={i} path={`conflicts.${i}`} cite={list(x.accounts).flatMap((a: J) => list(a.cite))}>
          {word(x.fact)}: {list(x.accounts).map((a: J) => `${word(a.source)} says ${word(a.says)}`).join("; ")}</Line>))} />

      <Section title="Other facts" items={list(r.unclassified).map((x: J, i: number) => (
        <Line key={i} path={`unclassified.${i}`} cite={x.cite}>{word(x.fact)}</Line>))} />

      <Section title="What the records don't say" items={missing.map((g) => (
        <li key={g.path} data-path={g.path} className="irgap">{g.about}: {g.why}</li>))} />

      <details className="irmore"><summary>The full timeline ({list(r.timeline).length} steps)</summary>
        <table className="small irtable"><tbody>{list(r.timeline).map((x: J, i: number) => (
          <tr key={i} data-path={`timeline.${i}`}><td className="num">{word(x.step)}</td><td>{t(x.at)}</td>
            <td>{word(x.actor)}{x.actor_kind === "automation" ? <span className="muted"> (automated)</span> : null}</td>
            <td>{word(x.what)} <Src cite={x.cite} /></td></tr>))}</tbody></table>
      </details>

      <details className="irmore"><summary>The records it was read from</summary>
        <ul>{list(r.sources).map((s: J, i: number) => (
          <li key={i} data-path={`sources.${i}`}>{word(s.kind)}: {s.provided === false ? "not provided" : `${word(s.entries)} entries, ${t(list(s.events_cover)[0])} to ${t(list(s.events_cover)[1])}`}</li>))}</ul>
      </details>
    </div>
  );
}
