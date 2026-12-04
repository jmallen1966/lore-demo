import { Component, type ReactNode } from "react";

// How the Lake's Rendered shows each kind of JSON file that has its own layout: laid out by code from the file as
// it is, nothing added and nothing left out that matters. Each source's record is shown the way that tool shows it
// (the ticket, the channel, the page, the episode); a file with no layout here is shown as a document tree.

type J = Record<string, any>;
type View = (props: { v: J; k: string }) => JSX.Element;

// --- small pieces shared by the views ---

const p2 = (n: number) => String(n).padStart(2, "0");
const toDate = (t: unknown): Date | null => {
  if (t === null || t === undefined || t === "") return null;
  const d = typeof t === "number" || /^\d+(\.\d+)?$/.test(String(t)) ? new Date(Number(t) * 1000) : new Date(String(t));
  return isNaN(d.getTime()) ? null : d;
};
const day = (d: Date) => d.toLocaleDateString(undefined, { weekday: "short", year: "numeric", month: "short", day: "numeric" });
// The browser's time zone as a short name (EDT, GMT+1), said once on each day's heading.
const zone = (d: Date) => d.toLocaleTimeString(undefined, { timeZoneName: "short" }).split(" ").pop() || "";
const clock = (d: Date) => `${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`;
// A time in the browser's time zone, with its date.
const at = (t: unknown) => { const d = toDate(t); return d ? `${day(d)} ${clock(d)}` : t ? String(t) : ""; };
// How long from one time to another, in plain words.
const span = (a: unknown, b: unknown) => {
  const x = toDate(a), y = toDate(b);
  if (!x || !y) return "";
  let s = Math.round((y.getTime() - x.getTime()) / 1000);
  if (s < 0) return "";
  if (s < 60) return `${s}s`;
  const d = Math.floor(s / 86400); s -= d * 86400;
  const h = Math.floor(s / 3600); s -= h * 3600;
  const m = Math.round(s / 60);
  return [d && `${d}d`, h && `${h}h`, m && `${m}m`].filter(Boolean).join(" ") || "0m";
};
const has = (x: unknown) => x !== null && x !== undefined && x !== "" && !(Array.isArray(x) && !x.length);
const list = (x: unknown): any[] => (Array.isArray(x) ? x : []);
const open = (key: string) => {
  const q = new URLSearchParams({ prefix: key.slice(0, key.lastIndexOf("/") + 1), key });
  window.location.hash = "#/lake?" + q.toString();
};
const folderOf = (k: string) => k.slice(0, k.lastIndexOf("/") + 1);
const FileLink = ({ to, children }: { to: string; children: ReactNode }) => <a className="lvlink" onClick={() => open(to)}>{children}</a>;

// A line of facts: label and value, the empty ones left out.
function Facts({ rows }: { rows: [string, ReactNode][] }) {
  const shown = rows.filter(([, v]) => has(v) && v !== false);
  return <dl className="lvfacts">{shown.map(([l, v]) => <div key={l}><dt>{l}</dt><dd>{v}</dd></div>)}</dl>;
}
function Head({ id, title, tags }: { id?: ReactNode; title: ReactNode; tags?: ReactNode[] }) {
  return (
    <div className="lvhead">
      {id && <div className="lvid">{id}</div>}
      <h2>{title}</h2>
      {tags && <div className="lvtags">{tags.filter(Boolean).map((t, i) => <span key={i} className="lvtag">{t}</span>)}</div>}
    </div>
  );
}
const Section = ({ title, note, children }: { title: string; note?: ReactNode; children: ReactNode }) => (
  <section className="lvsec"><h3>{title}{note && <span className="muted lvnote"> · {note}</span>}</h3>{children}</section>
);
const Text = ({ t }: { t?: string }) => (t ? <div className="lvtext">{t}</div> : null);

// Entries in time order, each under its day.
type Entry = { t: unknown; who?: ReactNode; kind?: ReactNode; what: ReactNode; quiet?: boolean };
function Timeline({ rows, kinds = true }: { rows: Entry[]; kinds?: boolean }) {
  const sorted = rows.map((r, i) => ({ ...r, d: toDate(r.t), i }))
    .sort((a, b) => (a.d && b.d ? a.d.getTime() - b.d.getTime() : 0) || a.i - b.i);
  let last = "";
  return (
    <div className="lvtablewrap"><table className="lvtable">
      <tbody>{sorted.map((r) => {
        const dd = r.d ? `${day(r.d)} · times in ${zone(r.d)}` : "";
        const head = dd && dd !== last ? (last = dd) : "";
        return [
          head ? <tr key={`d${r.i}`} className="lvday"><td colSpan={kinds ? 4 : 3}>{head}</td></tr> : null,
          <tr key={r.i} className={r.quiet ? "lvquiet" : ""}>
            <td className="lvtime">{r.d ? clock(r.d) : String(r.t ?? "")}</td>
            <td className="lvwho">{r.who}</td>
            {kinds && <td className="lvkind">{r.kind}</td>}
            <td className="lvwhat">{r.what}</td>
          </tr>,
        ];
      })}</tbody>
    </table></div>
  );
}
const Sev = ({ s }: { s?: string }) => (s ? <span className={`lvsev lvsev-${String(s).toLowerCase()}`}>{s}</span> : null);

// --- ticket.json: the incident ticket, as the ticketing system shows it ---

const FIELD: Record<string, string> = { assigned_to: "Assigned to", state: "State", priority: "Priority", close_code: "Close code",
  problem_id: "Problem", caused_by: "Caused by", assignment_group: "Assignment group", created: "Created" };
const field = (f: string) => FIELD[f] || f.replace(/_/g, " ");

const Ticket: View = ({ v, k }) => {
  const pd = v.pagerduty_incident;
  const rows: Entry[] = [
    ...list(v.work_notes).map((n) => ({ t: n.at, who: n.by, kind: "Work note", what: <Text t={n.text} /> })),
    ...list(v.comments).map((n) => ({ t: n.at, who: n.by, kind: "Comment", what: <Text t={n.text} /> })),
    ...list(v.activity).map((a) => ({ t: a.at, who: a.by, kind: "Change", quiet: true,
      what: a.field === "created" ? <>Created: {a.to}</> : <>{field(a.field)}: {has(a.from) ? <>{a.from} → </> : null}{a.to || "cleared"}</> })),
  ];
  return (
    <div className="lv">
      <Head id={v.number} title={v.short_description} tags={[v.state, v.priority, v.category]} />
      <Facts rows={[
        ["Service", v.cmdb_ci?.display_value ?? v.cmdb_ci], ["Assignment group", v.assignment_group], ["Assigned to", v.assigned_to],
        ["Opened", has(v.opened_at) && <>{at(v.opened_at)}{v.opened_by && <span className="muted"> by {v.opened_by}</span>}</>],
        ["Resolved", has(v.resolved_at) && <>{at(v.resolved_at)}{v.resolved_by && <span className="muted"> by {v.resolved_by}</span>}
          <span className="muted"> · {span(v.opened_at, v.resolved_at)} after opening</span></>],
        ["Closed", has(v.closed_at) && at(v.closed_at)],
        ["Raised from", has(v.correlation_id) && <>{v.correlation_display || "Correlation"} <code>{v.correlation_id}</code></>],
        ["PagerDuty", pd && (pd.number || pd.id) && <>#{pd.number} <code>{pd.id}</code></>],
      ]} />
      {v.description && <Section title="Description"><Text t={v.description} /></Section>}
      <Section title="Work" note="work notes, comments and every change, in order"><Timeline rows={rows} /></Section>
      {(has(v.close_code) || has(v.close_notes) || has(v.problem_id)) && <Section title="How it was closed">
        <Facts rows={[["Close code", v.close_code],
          ["Problem", has(v.problem_id) && <>{v.problem_id}{v.problem_short_description && <> · {v.problem_short_description}</>}</>],
          ["Caused by", v.caused_by]]} />
        <Text t={v.close_notes} />
      </Section>}
      <div className="muted lvfoot">Last updated at the source {at(v.sys_updated_on)} · {folderOf(k)}</div>
    </div>
  );
};

// --- slack.json: the incident channel, as a conversation ---

const EMOJI: Record<string, string> = { rotating_light: "🚨", white_check_mark: "✅", warning: "⚠️", fire: "🔥", eyes: "👀",
  heavy_check_mark: "✔️", x: "❌", red_circle: "🔴", large_green_circle: "🟢", arrow_up: "⬆️", arrow_down: "⬇️",
  speech_balloon: "💬", pager: "📟", mega: "📣", loudspeaker: "📢", hourglass: "⏳", tada: "🎉", thumbsup: "👍", "+1": "👍" };

const Slack: View = ({ v }) => {
  const users = new Map<string, J>(list(v.users).map((u) => [u.id, u]));
  const bots = new Map<string, J>(list(v.bots).map((b) => [b.id, b]));
  const who = (id?: string) => (id && (users.get(id)?.real_name || users.get(id)?.name || bots.get(id)?.name)) || id || "";
  const text = (t: string) => String(t || "")
    .replace(/<@([A-Z0-9]+)>/g, (_, id) => "@" + who(id))
    .replace(/<#[A-Z0-9]+\|([^>]+)>/g, "#$1")
    .replace(/<(https?:[^|>]+)\|([^>]+)>/g, "$2")
    .replace(/<(https?:[^>]+)>/g, "$1")
    .replace(/:([a-z0-9_+-]+):/g, (m, n) => EMOJI[n] || m);
  const c = v.channel || {};
  const msgs = list(v.messages);
  const people = list(c.members).filter((id) => users.has(id) || bots.has(id));
  const rows: Entry[] = msgs.map((m) => {
    const joined = m.subtype === "channel_join" || m.subtype === "channel_leave";
    const bot = m.subtype === "bot_message" || m.bot_id;
    return { t: m.ts, quiet: joined,
      who: joined ? "" : <span className={bot ? "lvbot" : ""}>{m.username || who(m.user || m.bot_id)}</span>,
      what: joined ? <>{who(m.user)} {m.subtype === "channel_join" ? "joined" : "left"} the channel</> : <Text t={text(m.text)} /> };
  });
  return (
    <div className="lv">
      <Head id={c.id} title={<>#{c.name}</>} />
      <Facts rows={[["Topic", c.topic?.value], ["Purpose", c.purpose?.value],
        ["Opened", has(c.created) && <>{at(c.created)}{c.creator && <span className="muted"> by {who(c.creator)}</span>}</>],
        ["Messages", msgs.filter((m) => !String(m.subtype || "").startsWith("channel_")).length]]} />
      {people.length > 0 && <Section title="In the channel">
        <ul className="lvpeople">{people.map((id) => {
          const u = users.get(id), b = bots.get(id);
          return <li key={id}>{u ? <>{u.real_name || u.name}{u.title && <span className="muted"> · {u.title}</span>}</> : <span className="lvbot">{b?.name} <span className="muted">· app</span></span>}</li>;
        })}</ul>
      </Section>}
      <Section title="Conversation"><Timeline rows={rows} kinds={false} /></Section>
    </div>
  );
};

// --- pagerduty.json: the page and its log ---

const LOG: Record<string, string> = { trigger: "Triggered", notify: "Notified", acknowledge: "Acknowledged", annotate: "Note",
  priority_change: "Priority changed", status_update: "Status update", responder_request: "Responders requested",
  responder_accept: "Responder joined", escalate: "Escalated", assign: "Reassigned", resolve: "Resolved", unacknowledge: "Unacknowledged",
  reach_trigger_limit: "Trigger limit", snooze: "Snoozed", urgency_change: "Urgency changed", reopen: "Reopened" };
const logKind = (t: string) => { const b = String(t || "").replace(/_log_entry$/, ""); return LOG[b] || b.replace(/_/g, " "); };

const PagerDuty: View = ({ v }) => {
  const refs = list(v.external_references);
  const slack = v.conference_bridge?.slack_channel;
  const rows: Entry[] = list(v.log_entries).map((e) => ({ t: e.created_at, who: e.agent, kind: logKind(e.type),
    what: <Text t={String(e.summary || "").replace(/^Note added: /, "").replace(/^Status update: /, "")} /> }));
  return (
    <div className="lv">
      <Head id={<>#{v.incident_number} <code>{v.id}</code></>} title={v.title}
        tags={[v.status, v.priority?.summary, v.urgency && `${v.urgency} urgency`]} />
      <Facts rows={[
        ["Service", v.service?.summary], ["Escalation policy", v.escalation_policy?.summary],
        ["Assigned to", list(v.assignments).map((a) => a.assignee).filter(Boolean).join(", ")],
        ["Triggered", has(v.created_at) && at(v.created_at)],
        ["Acknowledged", has(v.acknowledged_at) && <>{at(v.acknowledged_at)}<span className="muted"> · {span(v.created_at, v.acknowledged_at)} after the page</span></>],
        ["Resolved", has(v.resolved_at) && <>{at(v.resolved_at)}<span className="muted"> · {span(v.created_at, v.resolved_at)} after the page</span></>],
        ["Linked to", refs.length > 0 && refs.map((r) => `${r.system} ${r.number || r.id || ""}`).join(", ")],
        ["Slack channel", slack?.name && `#${slack.name}`],
      ]} />
      {v.description && <Section title="Description"><Text t={v.description} /></Section>}
      <Section title="Log" note="who was paged, who answered, and every update"><Timeline rows={rows} /></Section>
    </div>
  );
};

// --- itsi.json: the episode and the events grouped into it ---

const Itsi: View = ({ v }) => {
  const events = list(v.notable_events);
  const value = (e: J) => (has(e.value) ? `${e.value}${e.unit === "%" ? "%" : e.unit ? ` ${e.unit}` : ""}` : "");
  const limit = (e: J) => (has(e.threshold) ? `${e.threshold}${e.unit === "%" ? "%" : e.unit ? ` ${e.unit}` : ""}` : "");
  return (
    <div className="lv">
      <Head id={<>Episode <code>{v.episode_id}</code></>} title={v.title} tags={[v.status, v.severity && <Sev s={v.severity} />]} />
      <Facts rows={[
        ["Service", v.service], ["Entities", list(v.entities).join(", ")], ["Aggregation policy", v.aggregation_policy],
        ["First event", has(v.first_event_time) && at(v.first_event_time)],
        ["Last event", has(v.last_event_time) && <>{at(v.last_event_time)}<span className="muted"> · {span(v.first_event_time, v.last_event_time)} after the first</span></>],
        ["Events", v.event_count ?? events.length],
        ["Tickets", list(v.tickets).map((t) => `${t.system} ${t.number || ""}`).join(", ")],
      ]} />
      {v.description && <Section title="Description"><Text t={v.description} /></Section>}
      <Section title="Events" note="each KPI that crossed its threshold, in order">
        <div className="lvtablewrap"><table className="lvtable lvevents">
          <thead><tr><th>Time</th><th>Entity</th><th>KPI</th><th className="num">Value</th><th className="num">Threshold</th><th>Severity</th></tr></thead>
          <tbody>{[...events].sort((a, b) => (toDate(a.time)?.getTime() || 0) - (toDate(b.time)?.getTime() || 0)).map((e, i) => (
            <tr key={e.event_id || i}>
              <td className="lvtime" title={at(e.time)}>{toDate(e.time) ? clock(toDate(e.time)!) : e.time}</td>
              <td>{e.entity}</td>
              <td>{e.kpi_title || e.title}{e.source && <div className="muted lvsmall">{e.source}</div>}</td>
              <td className="num">{value(e)}</td>
              <td className="num muted">{limit(e)}</td>
              <td><Sev s={e.severity} /></td>
            </tr>))}</tbody>
        </table></div>
      </Section>
      {list(v.activity).length > 0 && <Section title="Activity">
        <Timeline rows={list(v.activity).map((a) => ({ t: a.time, who: a.by, kind: a.action, what: a.detail }))} />
      </Section>}
    </div>
  );
};

// --- pull.json: what was pulled for this incident ---

const Pull: View = ({ v, k }) => {
  const here = folderOf(k);
  const name = (key?: string) => (key ? key.split("/").pop() || key : "");
  return (
    <div className="lv">
      <Head id={v.incident} title="What was pulled" />
      <Facts rows={[["Pulled", has(v.made_at) && at(v.made_at)],
        ["Ticket", has(v.ticket) && <FileLink to={here + name(v.ticket)}>{name(v.ticket)}</FileLink>]]} />
      <Section title="Linked records" note="each link followed from the ticket">
        <div className="lvtablewrap"><table className="lvtable">
          <thead><tr><th>Source</th><th>Record</th><th>Found by</th><th>Read</th><th>When</th></tr></thead>
          <tbody>{list(v.links).map((l, i) => (
            <tr key={i}>
              <td>{l.source || l.record}</td>
              <td><code>{l.id}</code></td>
              <td>{l.via}</td>
              <td>{l.found ? <FileLink to={here + name(l.key)}>{name(l.key)}</FileLink> : <span className="lvmiss">not found{l.error ? `: ${l.error}` : ""}</span>}</td>
              <td className="lvtime">{at(l.fetched_at)}</td>
            </tr>))}</tbody>
        </table></div>
      </Section>
    </div>
  );
};

// --- similarity.json: the incident's statement, and what it was made with ---

const Similarity: View = ({ v }) => {
  const s = v.statement || {};
  const f = s.fields || {};
  const vec = v.vector || {};
  return (
    <div className="lv">
      <Head title="The incident in one statement" />
      <Facts rows={[["Symptom", f.symptom], ["Systems", list(f.entities).join(", ")],
        ["Signals", list(f.signals).length > 0 && <ul className="lvlist">{list(f.signals).map((x, i) => <li key={i}>{x}</li>)}</ul>],
        ["Cause", f.cause], ["Fix", f.action]]} />
      {s.text && <Section title="As compared" note="the fields joined into the one line that is turned into a vector"><Text t={s.text} /></Section>}
      <div className="muted lvfoot">Written from {s.from || "the replay"}{s.model && <> by {s.model}</>}{s.made_at && <>, {at(s.made_at)}</>}
        {vec.model && <> · vector: {vec.model}, {vec.dimension ?? list(vec.values).length} numbers</>}</div>
    </div>
  );
};

// --- group.json: the group, its members and its base ---

const Group: View = ({ v }) => {
  const members = list(v.members);
  const selected = new Set(list(v.selected).length ? list(v.selected) : members);
  const base = v.base || {};
  const replay = (n: string) => `incidents/${n}/replay/replay.json`;
  return (
    <div className="lv">
      <Head id={v.id && <>Group <code>{v.id}</code></>} title={v.label} />
      <Text t={v.sentence} />
      <Facts rows={[
        ["Base incident", base.incident && <><FileLink to={replay(base.incident)}>{base.incident}</FileLink>
          {base.chosen_by && <span className="muted"> · chosen by {base.chosen_by}</span>}{base.chosen_at && <span className="muted">, {at(base.chosen_at)}</span>}</>],
        ["Brought together at", has(v.threshold) && <>likeness {v.threshold} or more</>],
        ["Named by", v.model],
        ["Split from", v.split_from], ["Merged into", v.merged_into], ["Split into", list(v.split_into).join(", ")],
        ["Retired", v.retired && "yes, every incident moved to another group"],
      ]} />
      <Section title="Incidents" note={`${members.length} in the group`}>
        <ul className="lvmembers">{members.map((n) => (
          <li key={n} className={selected.has(n) ? "" : "lvout"}>
            <FileLink to={replay(n)}>{n}</FileLink>
            {n === base.incident && <span className="lvtag">base</span>}
            {!selected.has(n) && <span className="muted"> · left out</span>}
          </li>))}</ul>
      </Section>
      {v.vector?.model && <div className="muted lvfoot">Vector: {v.vector.of || "the group"}, {v.vector.model}, {v.vector.dimension ?? list(v.vector.values).length} numbers
        {list(v.vector.without).length > 0 && <> · without {list(v.vector.without).join(", ")}, which have none</>}</div>}
    </div>
  );
};

// --- runbook.json: the group's runbook, made from its base incident ---

const FORK: Record<string, string> = { ruled_out: "Ruled out", declined: "Declined", held: "Held", chosen: "Chosen" };
const forkKind = (k: string) => FORK[k] || String(k || "").replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

const Runbook: View = ({ v, k }) => {
  const doc = v.runbook || {};
  const c = v.checks || {};
  const steps = list(doc.steps);
  const forks = list(doc.forks), rails = list(doc.guardrails);
  const marks = (n: number) => [
    ...forks.filter((f) => f.step === n).map((f) => <span key={`f${f.id}`} className="lvtag">fork · {f.id}</span>),
    ...rails.filter((g) => g.step === n).map((g) => <span key={`g${g.id}`} className="lvtag lvrail">{g.kind === "never" ? "never" : "approval"} · {g.id}</span>),
  ];
  const acts = (xs: unknown) => list(xs).map((n) => `#${n}`).join(", ");
  const problems = (x: unknown) => list(x).length;
  const CHECKS: [string, boolean, ReactNode][] = [
    ["Steps numbered 1 to " + (c.steps ?? steps.length), c.numbered !== false, null],
    ["Steps in the base's order", c.in_base_order !== false, null],
    ["Every step rests on acts in the base", !problems(c.unknown_acts), acts(c.unknown_acts)],
    ["Every fork in the base is carried", !problems(c.forks_missing), list(c.forks_missing).join(", ")],
    ["Every guardrail in the base is carried", !problems(c.guardrails_missing), list(c.guardrails_missing).join(", ")],
    ["Every fork and guardrail points at a step", !problems(c.bad_step_refs), list(c.bad_step_refs).join(", ")],
    ["No person's name left", !problems(c.names_left), list(c.names_left).join(", ")],
  ];
  return (
    <div className="lv">
      <Head id="Runbook" title={<>Made from {v.base ? <FileLink to={`incidents/${v.base}/replay/replay.json`}>{v.base}</FileLink> : "the base"}</>} />
      <Facts rows={[["Steps", steps.length], ["Forks", forks.length], ["Guardrails", rails.length],
        ["Written by", v.model], ["Made", has(v.made_at) && at(v.made_at)]]} />
      <Section title="How it starts">
        <ul className="lvlist">{list(doc.starts_with).map((x, i) => <li key={i}>{x.signal}{list(x.acts).length > 0 && <span className="muted"> · {acts(x.acts)}</span>}</li>)}</ul>
      </Section>
      <Section title="Steps" note="each taken by a role; the base's acts it came from on the right">
        <div className="lvtablewrap"><table className="lvtable">
          <thead><tr><th className="num">#</th><th>Who</th><th>Do</th><th>Base acts</th></tr></thead>
          <tbody>{steps.map((x) => (
            <tr key={x.step}>
              <td className="num">{x.step}</td>
              <td className="lvrole">{x.role}</td>
              <td>{x.do}{x.reason && <div className="muted lvsmall">Why: {x.reason}</div>}
                {marks(x.step).length > 0 && <div className="lvmarks">{marks(x.step)}</div>}</td>
              <td className="muted lvtime">{acts(x.acts)}</td>
            </tr>))}</tbody>
        </table></div>
      </Section>
      {forks.length > 0 && <Section title="Forks" note="where the team chose one path over another">
        <ul className="lvitems">{forks.map((f) => (
          <li key={f.id}><strong>{forkKind(f.kind)}</strong> <span className="muted">· step {f.step}</span><br />{f.decision}: {f.taken}
            {list(f.set_aside).length > 0 && <div className="muted">Set aside: {list(f.set_aside).join("; ")}</div>}
            {f.reason && <div className="muted">{f.reason}</div>}</li>))}</ul>
      </Section>}
      {rails.length > 0 && <Section title="Guardrails" note="what the team kept to">
        <ul className="lvitems">{rails.map((g) => (
          <li key={g.id}><strong>{g.kind === "never" ? "Never" : "Only with approval"}</strong> <span className="muted">· step {g.step}</span><br />{g.action}
            {g.approver && <>, approved by {g.approver}</>}{g.condition && <div className="muted">When: {g.condition}</div>}
            {g.reason && <div className="muted">{g.reason}</div>}</li>))}</ul>
      </Section>}
      <Section title="Checks" note="made by code on the runbook against the base's replay">
        <ul className="lvchecks">{CHECKS.map(([label, ok, what]) => (
          <li key={label} className={ok ? "ok" : "bad"}>{ok ? "✓" : "✗"} {label}{!ok && what ? <span>: {what}</span> : null}</li>))}
          {problems(c.clock_times) > 0 && <li className="warn">! Clock times in the words, to look at: {list(c.clock_times).join(", ")}</li>}
          {problems(c.left_out) > 0 && <li className="note">· {problems(c.left_out)} of the base's acts left out as chatter, for a person to confirm: {acts(c.left_out)}</li>}
        </ul>
      </Section>
      <div className="muted lvfoot">{folderOf(k)}</div>
    </div>
  );
};

// --- which view a file gets ---

const VIEWS: [RegExp, View][] = [
  [/^incidents\/[^/]+\/inputs\/ticket\.json$/, Ticket],
  [/^incidents\/[^/]+\/inputs\/slack\.json$/, Slack],
  [/^incidents\/[^/]+\/inputs\/pagerduty\.json$/, PagerDuty],
  [/^incidents\/[^/]+\/inputs\/itsi\.json$/, Itsi],
  [/^incidents\/[^/]+\/inputs\/pull\.json$/, Pull],
  [/^incidents\/[^/]+\/replay\/similarity\.json$/, Similarity],
  [/^groups\/[^/]+\/group\.json$/, Group],
  [/^groups\/[^/]+\/runbook\.json$/, Runbook],
];
export const viewOf = (k: string): View | undefined => VIEWS.find(([re]) => re.test(k))?.[1];

// A file whose shape the view doesn't expect falls back to the document tree, rather than a blank page.
export class Fallback extends Component<{ fallback: ReactNode; children: ReactNode; k: string }, { failed: string | null }> {
  state = { failed: null as string | null };
  static getDerivedStateFromError() { return { failed: "x" }; }
  componentDidUpdate(prev: { k: string }) { if (prev.k !== this.props.k && this.state.failed) this.setState({ failed: null }); }
  render() { return this.state.failed ? this.props.fallback : this.props.children; }
}
