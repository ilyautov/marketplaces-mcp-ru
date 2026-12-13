const menu = document.querySelector(".menu-toggle");
const navigation = document.getElementById("navigation");
const narrow = window.matchMedia("(max-width: 999px)");

function closeMenu() {
  menu.setAttribute("aria-expanded", "false");
}

menu.hidden = false;
menu.addEventListener("click", () => {
  const expanded = menu.getAttribute("aria-expanded") === "true";
  menu.setAttribute("aria-expanded", String(!expanded));
});
narrow.addEventListener("change", closeMenu);
document.addEventListener("click", event => {
  if (!menu.contains(event.target)) closeMenu();
});
document.addEventListener("focusin", event => {
  if (!navigation.contains(event.target) && event.target !== menu) closeMenu();
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && menu.getAttribute("aria-expanded") === "true") {
    closeMenu();
    menu.focus();
  }
});

const statusMessage = document.getElementById("copy-status");
let statusTimer;
function announce(text) {
  statusMessage.textContent = text;
  clearTimeout(statusTimer);
  statusTimer = setTimeout(() => { statusMessage.textContent = ""; }, 2500);
}

for (const line of document.querySelectorAll(".prompt, .command")) {
  const text = line.textContent.trim();
  const button = document.createElement("button");
  button.type = "button";
  button.className = "copy-btn";
  button.title = line.matches(".command") ? "Скопировать команду" : "Скопировать запрос";
  button.setAttribute("aria-label", button.title + " «" + text + "»");
  button.innerHTML = '<svg class="icon" aria-hidden="true"><use href="#copy"/></svg>';
  const icon = button.querySelector("use");
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(text);
      button.classList.add("done");
      icon.setAttribute("href", "#check");
      announce("Скопировано");
      setTimeout(() => {
        icon.setAttribute("href", "#copy");
        button.classList.remove("done");
      }, 1600);
    } catch {
      const selection = window.getSelection();
      const range = document.createRange();
      range.selectNodeContents(line.firstChild);
      selection.removeAllRanges();
      selection.addRange(range);
      announce("Текст выделен. Скопируйте его вручную.");
    }
  });
  line.append(button);
}
