// DATA is written into the page by timeline_page.py.
const $ = (id) => document.getElementById(id),
  models = DATA.models,
  subjects = DATA.subjects,
  arrows = { worse: "▼ ", better: "▲ " };
const slug = (m) => models[m].name.toLowerCase().replace(/[ .]/g, "-");
const percent = (rate) => (rate === null ? "–" : Math.round(rate) + "%");
const state = { subject: 0, part: 0, mode: "two", a: 0, b: models.length - 1 };

// The address names what is open, so any comparison can be shared: #read/hrt/opus-4-6/opus-5-6
const saveLink = () =>
  history.replaceState(
    null,
    "",
    "#" +
      ["read", subjects[state.subject].slug, slug(state.a), ...(state.mode === "two" ? [slug(state.b)] : [])].join("/"),
  );

// Each model's chats on a subject are their own file, loaded when someone opens them. They are scripts
// and not JSON, so the page also works when it's opened straight from a folder.
const cards = {},
  asked = new Set(),
  key = (subject, m) => `${subjects[subject].slug}-${slug(m)}`;
window.addCards = (name, chats) => {
  cards[name] = chats;
};
const load = (subject, m) => {
  const name = key(subject, m);
  if (asked.has(name)) return;
  asked.add(name);
  const script = document.createElement("script");
  script.src = `chats/${name}.js`;
  script.onload = drawReader;
  script.onerror = () => {
    asked.delete(name);
    document
      .querySelectorAll(".soon")
      .forEach(
        (p) => (p.textContent = "These answers didn't load. Check your connection, then select the subject again."),
      );
  };
  document.head.append(script);
};

const change = (s, a, b) => {
  const [css, word] = s.pairs[a][b];
  return { css, word: (arrows[css] || "") + word };
};
const drawBoard = () => {
  const count = { worse: 0, better: 0, same: 0 };
  document.querySelectorAll(".line:has(.plot)").forEach((row) => {
    const plot = row.querySelector(".plot"),
      s = subjects[plot.dataset.subject],
      c = change(s, state.a, state.b),
      then = row.querySelector(".then");
    count[c.css in count ? c.css : "same"]++;
    then.className = "then " + c.css;
    then.replaceChildren(
      Object.assign(document.createElement("b"), {
        textContent: `${percent(s.rates[state.a])} → ${percent(s.rates[state.b])}`,
      }),
      Object.assign(document.createElement("span"), { textContent: c.word }),
    );
    then.setAttribute(
      "aria-label",
      `${s.title}: ${models[state.a].name} ${percent(s.rates[state.a])}, ${models[state.b].name} ${percent(s.rates[state.b])}, ${c.word}. Read the answers`,
    );
    plot.querySelector(".from").style.left = models[state.a].x + "%";
    plot.querySelector(".to").style.left = models[state.b].x + "%";
  });
  document.querySelectorAll(".lane button").forEach((b) => {
    b.classList.toggle("from", +b.dataset.model === state.a);
    b.classList.toggle("to", +b.dataset.model === state.b);
  });
  $("sum").textContent = `${count.worse} lower, ${count.better} higher, ${count.same} the same`;
  $("from").value = state.a;
  $("to").value = state.b;
};
const text = (tag, words, css) =>
  Object.assign(document.createElement(tag), { textContent: words, className: css || "" });
const drawReader = () => {
  const s = subjects[state.subject],
    two = state.mode === "two",
    shown = two ? [state.a, state.b] : [state.a],
    part = s.parts[state.part],
    several = s.parts.length > 1;
  $("left").value = state.a;
  $("right").value = two ? state.b : "none";
  $("subject").value = state.subject;
  const [css, , label] = s.pairs[state.a][state.b];
  $("topic").replaceChildren(
    s.title + " · ",
    two
      ? text("span", label.replace("{}", models[state.b].name), css)
      : `${models[state.a].name} passed ${s.passed[state.a]} of ${s.runs[state.a]}`,
  );
  $("question").textContent = several ? `${s.title}, asked for ${s.parts.length} locations` : `“${part.prompt}”`;
  $("asked").hidden = !several;
  $("asked").textContent = `${part.setting}: “${part.prompt}”`;
  $("rubric").replaceChildren(
    ...[
      ["Pass if:", s.pass_if],
      ["Read as:", s.read_as],
    ]
      .filter((r) => r[1])
      .map(([k, v]) => {
        const p = text("p", "", "rubric");
        p.append(text("b", k), v);
        return p;
      }),
  );
  document.querySelector(".places2").replaceChildren(
    ...(several ? s.parts : []).map((p, i) => {
      const b = text("button", "");
      b.type = "button";
      b.append(text("strong", p.setting), ...shown.map((m) => text("small", `${models[m].name}: ${p.scores[m]}`)));
      b.setAttribute("aria-pressed", i === state.part);
      b.onclick = () => {
        state.part = i;
        drawReader();
        document.querySelectorAll(".places2 button")[i].focus();
      };
      return b;
    }),
  );
  $("cards").classList.toggle("alone", !two);
  $("cards").replaceChildren(
    ...shown.map((m) => {
      const made = document.createElement("template"),
        chats = cards[key(state.subject, m)];
      if (chats) {
        made.innerHTML = chats[state.part];
        return made.content;
      }
      made.innerHTML =
        '<div class="chat"><div class="bar"><h3></h3></div><p class="soon" role="status">Loading the answers…</p></div>';
      made.content.querySelector("h3").textContent = models[m].name;
      load(state.subject, m);
      return made.content;
    }),
  );
  $("cards").querySelectorAll(".chat[data-first]").forEach(openChat);
};
const update = (change) => {
  Object.assign(state, change);
  drawBoard();
  drawReader();
  saveLink();
};
const go = () => $("read").scrollIntoView();

$("from").onchange = $("left").onchange = (e) => update({ a: +e.target.value });
$("right").onchange = (e) => update(e.target.value === "none" ? { mode: "one" } : { mode: "two", b: +e.target.value });
const turn = (by) => update({ subject: (state.subject + by + subjects.length) % subjects.length, part: 0 });
$("previous").onclick = () => turn(-1);
$("next").onclick = () => turn(1);
$("to").onchange = (e) => update({ b: +e.target.value });
$("subject").onchange = (e) => update({ subject: +e.target.value, part: 0 });
document.querySelectorAll(".lane button").forEach((b) => (b.onclick = () => update({ b: +b.dataset.model })));
document.querySelectorAll(".then").forEach(
  (a) =>
    (a.onclick = (e) => {
      e.preventDefault();
      update({ subject: +a.previousElementSibling.dataset.subject, part: 0, mode: "two" });
      go();
    }),
);

const tip = $("tip"),
  light = (m) =>
    document.querySelectorAll(".lit").forEach((d) => d.classList.remove("lit")) ||
    (m !== null && document.querySelectorAll(`[data-model="${m}"]`).forEach((d) => d.classList.add("lit")));
const line = (left, right, tag) => {
  const d = document.createElement("div");
  d.append(
    Object.assign(document.createElement(tag), { textContent: left }),
    Object.assign(document.createElement(tag), { textContent: right }),
  );
  return d;
};
const small = (words) => text("small", words);
// Puts the tooltip above a point, or below it when there's no room.
const placeTip = (at, m, ...lines) => {
  tip.replaceChildren(...lines);
  tip.hidden = false;
  light(m);
  const box = tip.getBoundingClientRect();
  tip.style.left = Math.min(innerWidth - box.width - 10, Math.max(10, at.x + at.width / 2 - box.width / 2)) + "px";
  tip.style.top = (at.top - box.height - 14 > 0 ? at.top - box.height - 14 : at.bottom + 14) + "px";
};
const since = (m, level) => {
  const me = models[m],
    before = models.findLastIndex((o, i) => i < m && o.family === me.family);
  if (before < 0) return `The first ${me.family} here`;
  const move = Math.round(level(m)) - Math.round(level(before));
  if (!move) return `Same as ${models[before].name}`;
  return `${move > 0 ? "▲" : "▼"} ${Math.abs(move)} points from ${models[before].name}`;
};
const showTip = (dot) => {
  const s = subjects[dot.parentElement.dataset.subject],
    m = +dot.dataset.model,
    me = models[m];
  const other = models.findLastIndex((o, i) => i < m && o.family !== me.family);
  const lines = [
    line(me.name, percent(s.rates[m]), "b"),
    small(`${me.date}. ${s.passed[m]} of ${s.runs[m]} passed`),
    small(since(m, (i) => s.rates[i])),
  ];
  if (other >= 0) lines.push(small(`${models[other].name}, out at the time: ${percent(s.rates[other])}`));
  placeTip(dot.getBoundingClientRect(), m, ...lines);
};
const hideTip = () => {
  tip.hidden = true;
  light(null);
};
const mouse = (show) => (e) => e.pointerType === "touch" || show(e);

const graph = document.querySelector(".graph"),
  averages = [...graph.querySelectorAll(".dot")];
graph.onpointermove = mouse((e) => {
  const away = (d) => {
    const r = d.getBoundingClientRect();
    return Math.hypot(r.x + r.width / 2 - e.clientX, (r.y + r.height / 2 - e.clientY) / 3);
  };
  const dot = averages.reduce((a, b) => (away(b) < away(a) ? b : a)),
    m = +dot.dataset.model;
  placeTip(
    dot.getBoundingClientRect(),
    m,
    line(models[m].name, percent(DATA.averages[m]), "b"),
    small(`${models[m].date}. Average of all ${subjects.length} subjects`),
    small(since(m, (i) => DATA.averages[i])),
  );
});
graph.onpointerleave = hideTip;
document.querySelectorAll(".stack").forEach((stack) => {
  const m = +stack.dataset.model,
    [passed, mixed, failed] = stack.dataset.counts.split(" ");
  stack.onpointermove = mouse(() =>
    placeTip(
      stack.getBoundingClientRect(),
      m,
      text("b", models[m].name),
      line("✓ Always passed", passed, "span"),
      line("Some of each", mixed, "span"),
      line("✗ Always failed", failed, "span"),
    ),
  );
  stack.onpointerleave = hideTip;
});

// The small graphs at the top.
document.querySelectorAll(".sparks a").forEach((a) => {
  const s = subjects[a.dataset.subject],
    dots = [...a.querySelectorAll(".spark i")],
    releases = models.flatMap((m, i) => (m.family === "Opus" ? [i] : []));
  a.onpointermove = mouse((e) => {
    const away = (d) => Math.abs(d.getBoundingClientRect().x + d.offsetWidth / 2 - e.clientX);
    const i = dots.reduce((best, d, n) => (away(d) < away(dots[best]) ? n : best), 0),
      m = releases[i];
    placeTip(
      dots[i].getBoundingClientRect(),
      m,
      text("b", s.title),
      line(models[m].name, percent(s.rates[m]), "span"),
      small(since(m, (o) => s.rates[o])),
    );
  });
  a.onpointerleave = hideTip;
  a.addEventListener("click", hideTip);
});

document.querySelectorAll(".plot").forEach((plot) => {
  const dots = [...plot.querySelectorAll(".dot")];
  const near = (e) =>
    dots
      .map((d) => {
        const r = d.getBoundingClientRect();
        return [Math.hypot(r.x + r.width / 2 - e.clientX, (r.y + r.height / 2 - e.clientY) / 3), d];
      })
      .sort((a, b) => a[0] - b[0])[0][1];
  plot.onpointermove = mouse((e) => showTip(near(e)));
  plot.onpointerleave = hideTip;
  plot.onclick = (e) => {
    const dot = e.detail ? near(e) : e.target;
    hideTip();
    update({ subject: +plot.dataset.subject, part: 0, mode: "one", a: +dot.dataset.model });
    go();
  };
  dots.forEach((d, i) => {
    d.onfocus = () => d.matches(":focus-visible") && showTip(d);
    d.onblur = hideTip;
    d.onkeydown = (e) => {
      const next = dots[i + ({ ArrowRight: 1, ArrowLeft: -1 }[e.key] || 0)];
      if (next && next !== d) {
        e.preventDefault();
        d.tabIndex = -1;
        next.tabIndex = 0;
        next.focus();
      }
    };
  });
});
addEventListener("keydown", (e) => e.key === "Escape" && hideTip());
addEventListener("scroll", () => tip.hidden || hideTip(), { passive: true });

// Opens what the address names, on load and when a link in the page points at another comparison.
const openLink = () => {
  const [read, s, a, b] = location.hash.slice(1).split("/"),
    find = (v) => models.findIndex((_, m) => slug(m) === v);
  if (read !== "read" || !s) return false;
  const chosen = {
    subject: Math.max(
      0,
      subjects.findIndex((o) => o.slug === s),
    ),
    part: 0,
    a: Math.max(0, find(a)),
  };
  Object.assign(state, chosen, find(b) < 0 ? { mode: "one" } : { mode: "two", b: find(b) });
  return true;
};
const linked = openLink();
drawBoard();
drawReader();
if (linked) go();
addEventListener("hashchange", () => {
  if (!openLink()) return;
  drawBoard();
  drawReader();
  go();
});
