// Lets the styles know that scripts run. Without them, every page still shows all its text.
document.documentElement.classList.add("js");
const press = (buttons, chosen) => buttons.forEach((b) => b.setAttribute("aria-pressed", b === chosen));
const say = (words) => {
  document.getElementById("said").textContent = words;
};

const copy = document.getElementById("copy");
copy.hidden = false;
copy.onclick = async () => {
  const link = document.querySelector('link[rel="canonical"]').href;
  try {
    await navigator.clipboard.writeText(link);
    copy.textContent = "Copied";
  } catch {
    copy.textContent = link;
  }
  say(copy.textContent);
};

// A web server opens the index.html in a folder by itself. Opened from disk, a page has to name it.
if (location.protocol === "file:")
  for (const link of document.querySelectorAll("a[href]")) {
    const url = new URL(link.href);
    if (url.protocol === "file:" && url.pathname.endsWith("/")) link.href = url.pathname + "index.html" + url.hash;
  }
