const showModel = (part, side) => {
  part.querySelectorAll(".chat").forEach((chat, i) => chat.classList.toggle("on", i === side));
  const buttons = part.querySelectorAll(".pick button");
  press(buttons, buttons[side]);
};
const showPart = (chosen) => {
  const section = chosen.closest("section"),
    parts = [...section.querySelectorAll(".part")];
  parts.forEach((part) => (part.hidden = part !== chosen));
  const buttons = section.querySelectorAll(".settings button");
  press(buttons, buttons[parts.indexOf(chosen)]);
};

for (const section of document.querySelectorAll("section")) {
  const parts = [...section.querySelectorAll(".part")];
  parts.forEach((part) => {
    part.querySelectorAll(".pick button").forEach((b, side) => (b.onclick = () => showModel(part, side)));
    part.querySelectorAll(".chat[data-first]").forEach(openChat);
    showModel(part, 1);
  });
  section.querySelectorAll(".settings button").forEach((b, i) => (b.onclick = () => showPart(parts[i])));
  showPart(parts[0]);
}
for (const link of document.querySelectorAll(".row a"))
  link.onclick = () => {
    const target = document.querySelector(link.getAttribute("href"));
    if (target.matches(".part")) showPart(target);
    if (!link.dataset.side) return;
    const part = target.matches(".part") ? target : target.querySelector(".part:not([hidden])");
    showModel(part, Number(link.dataset.side));
    if (link.dataset.sample) showAnswer(part.querySelectorAll(".chat")[link.dataset.side], link.dataset.sample);
  };
// A link to one location, opened from elsewhere, points at something that was just hidden.
const linked = location.hash && document.getElementById(location.hash.slice(1));
if (linked && linked.matches(".part")) {
  showPart(linked);
  linked.scrollIntoView();
}
