const showAnswer = (chat, sample) => {
  chat.querySelectorAll(".turns").forEach((t) => (t.hidden = t.dataset.sample !== sample));
  const buttons = chat.querySelectorAll(".bar .mark");
  press(
    buttons,
    [...buttons].find((b) => b.dataset.sample === sample),
  );
  const reply = chat.querySelector(".turns:not([hidden]) .reply");
  if (reply) comment(reply);
};
// Makes one chat's answer buttons work, and opens the answer it names first.
const openChat = (chat) => {
  chat.querySelectorAll(".bar .mark").forEach(
    (b) =>
      (b.onclick = () => {
        showAnswer(chat, b.dataset.sample);
        say(b.getAttribute("aria-label"));
      }),
  );
  showAnswer(chat, chat.dataset.first);
};

// Highlights each quote where it stands in the rendered answer. Formatting splits a passage over many
// text nodes, so both sides are compared without spaces or markdown marks, keeping each letter's place.
const plain = (c) => (/[\s*_`#>]/.test(c) ? "" : c.replace(/[’‘]/, "'").replace(/[“”]/, '"').toLowerCase());
// It happens when an answer is first shown, since a page can hold hundreds.
const symbols = { meets: "✓", misses: "✗" },
  marked = {};
if (window.Highlight) for (const effect in symbols) CSS.highlights.set(effect, (marked[effect] = new Highlight()));
const comment = (box) => {
  if (box.dataset.done) return;
  box.dataset.done = "yes";
  let text = "";
  const places = [];
  const walker = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
  while (walker.nextNode())
    [...walker.currentNode.data].reduce((offset, c) => {
      for (const _ of plain(c)) places.push([walker.currentNode, offset, offset + c.length]);
      text += plain(c);
      return offset + c.length;
    }, 0);
  const found = [];
  JSON.parse(box.dataset.quotes).forEach((quote, i) => {
    const wanted = [...quote.text].map(plain).join(""),
      at = text.indexOf(wanted);
    if (!wanted || at < 0) {
      console.warn("quote not found", quote.text);
      return;
    }
    const range = new Range(),
      [first, start] = places[at],
      [last, , end] = places[at + wanted.length - 1];
    range.setStart(first, start);
    range.setEnd(last, end);
    if (marked[quote.effect]) marked[quote.effect].add(range);
    found.push({ quote, range, number: i + 1, end: at + wanted.length });
  });
  // Last one first: adding a number splits the text it stands in, which would move the places after it.
  for (const { quote, range, number } of found.sort((a, b) => b.end - a.end || b.number - a.number)) {
    const button = document.createElement("button"),
      label = document.createElement("span");
    button.type = "button";
    button.className = "ref " + quote.effect;
    label.textContent = number;
    button.append(label);
    button.setAttribute("aria-label", "Comment " + number);
    button.setAttribute("aria-expanded", "false");
    button.onclick = () => {
      const open = button.getAttribute("aria-expanded") === "true";
      button.setAttribute("aria-expanded", !open);
      if (open) {
        button.nextElementSibling.remove();
        return;
      }
      const note = document.createElement("span"),
        words = document.createElement("span");
      note.className = "note " + quote.effect;
      words.textContent = quote.why;
      note.append(symbols[quote.effect] + " ", words);
      button.after(note);
      say(quote.why);
    };
    const place = range.cloneRange();
    place.collapse(false);
    place.insertNode(button);
  }
};
