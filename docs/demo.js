// A scripted conversation. Messages, calculations and confirmations live only on this page.
(() => {
  const demo = document.getElementById("demo");
  const tasks = demo.querySelector(".demo-tasks");
  const stage = demo.querySelector(".demo-stage");
  const log = document.getElementById("demo-reply");
  const controls = stage.querySelector(".demo-replies");
  const presence = document.getElementById("demo-presence");
  const idle = presence.textContent;
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  const money = value => value.toLocaleString("ru-RU") + " ₽";
  const days = n => n + " " + (n === 1 ? "день" : n <= 4 ? "дня" : "дней");
  const defaults = { task: "profit", horizon: 7, discount: 10, tone: 0, price: false, review: false };
  let state = { ...defaults };

  const weeks = [
    { label: "1–7 ноября", sales: 240000, cost: 120000, fees: 40000, ads: 20000 },
    { label: "8–14 ноября", sales: 252000, cost: 126000, fees: 44000, ads: 34000 },
  ];
  const products = [
    { name: "Термос", units: 12, daily: 6, price: 1500 },
    { name: "Фонарь", units: 20, daily: 4, price: 900 },
    { name: "Плед", units: 36, daily: 3, price: 1800 },
    { name: "Рюкзак", units: 80, daily: 2, price: 3200 },
    { name: "Сумка", units: 48, daily: 1, price: 2400 },
  ];
  const replies = [
    "Здравствуйте! Простите, что перепутали цвет. Откройте заказ, выберите возврат и приложите фото сумки. Если нужна помощь, напишите нам в чат заказа.",
    "Простите за ошибку с цветом! Напишите нам в чат заказа, поможем с возвратом.",
  ];

  function table(label, columns, rows) {
    return `<table aria-label="${label}">
      <thead><tr>${columns.map(title => `<th scope="col">${title}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(([name, ...values]) => `<tr><th scope="row">${name}</th>${values.map(value => `<td>${value}</td>`).join("")}</tr>`).join("")}</tbody>
    </table>`;
  }

  function options(label, key, choices) {
    return `<div class="demo-options" role="group" aria-label="${label}"><span>${label}</span>
      ${choices.map(([value, text]) => `<button type="button" data-choice="${key}" value="${value}" aria-pressed="${state[key] === value}">${text}</button>`).join("")}
    </div>`;
  }

  function quickReply(key, label) {
    return `<button type="button" data-action="${key}">${label}</button>`;
  }

  function confirm(label) {
    return `<div class="demo-actions">${quickReply("confirmed", label)}${quickReply("cancelled", "Отменить")}</div>`;
  }

  const net = weeks.map(w => w.sales - w.cost - w.fees - w.ads);
  const difference = net[0] - net[1];
  const ads = weeks[1].ads - weeks[0].ads;

  function profit() {
    const chart = weeks.map((week, i) => `<div><span>${week.label}</span>
      <span class="demo-bar" aria-hidden="true"><i style="width:${100 * net[i] / net[0]}%"></i></span>
      <b>${money(net[i])}</b></div>`).join("");
    return {
      activity: "Сравниваю две недели продаж",
      body: `<p>Прибыль упала на <b>${Math.round(difference / net[0] * 100)} %</b>. Главная причина — реклама. На неё потратили на <b>${money(ads)}</b> больше.</p>
        <div class="demo-chart">${chart}</div>
        <p>Показать, откуда взялась разница в ${money(difference)}?</p>`,
      choices: quickReply("expenses", "Да, покажи расчёт") + quickReply("ads", "А с прежним бюджетом?"),
    };
  }

  function expenses() {
    const costs = [["Выручка", "sales"], ["Себестоимость", "cost"], ["Площадка", "fees"], ["Реклама", "ads"]];
    return {
      activity: "Сверяю выручку и расходы",
      body: `<p>Площадка — это комиссия и логистика. Прибыль до налогов.</p>
        ${table("Расчёт прибыли в рублях", ["Рубли", "1–7 ноя.", "8–14 ноя."], [
          ...costs.map(([label, key]) => [label, ...weeks.map(w => w[key].toLocaleString("ru-RU"))]),
          ["Прибыль", ...net.map(n => n.toLocaleString("ru-RU"))],
        ])}`,
      choices: quickReply("ads", "А если бы расходы на рекламу не выросли?"),
    };
  }

  function advertising() {
    return {
      activity: "Пересчитываю прибыль",
      body: `<p>При том же объёме продаж и прежнем бюджете на рекламу прибыль составила бы <b>${money(net[1] + ads)}</b>. Это на ${money(ads - difference)} больше, чем за первую неделю.</p>
        <p>Но если сократить рекламу, продажи тоже могут измениться.</p>`,
      choices: quickReply("expenses", "Покажи расчёт за обе недели"),
    };
  }

  function stock() {
    const ending = products.filter(item => item.units <= item.daily * state.horizon);
    const first = ending[0];
    return {
      activity: "Проверяю остатки и продажи",
      body: `<p>Термосов хватит всего на <b>${days(first.units / first.daily)}</b>. Вот что закончится за ${days(state.horizon)}.</p>
        ${table("Запасы на " + days(state.horizon), ["Товар", "Остаток", "В день", "Хватит на"],
          ending.map(item => [item.name, item.units + " шт.", item.daily + " шт.", days(item.units / item.daily)]))}
        <p>Считаю по текущим продажам, без новых поставок.</p>`,
      choices: options("Прогноз", "horizon", [3, 7, 14].map(n => [n, days(n)])),
    };
  }

  function price(revised = false) {
    const slow = products.filter(item => item.units > item.daily * 30);
    const { discount, price: done } = state;
    const stockInfo = revised ? "Пересчитал" :
      `Рюкзаков хватит на ${days(slow[0].units / slow[0].daily)}, сумок — на ${days(slow[1].units / slow[1].daily)}. Вот цены`;
    return {
      activity: done ? "Сверяю цены в демо" : "Считаю цены со скидкой",
      body: `<p>${done ? `Снизил цены на <b>${discount} %</b> только в демо. В кабинете площадки ничего не изменилось.`
        : `${stockInfo} со скидкой <b>${discount} %</b>.`}</p>
        ${table("Изменение цен", ["Товар", "Было", done ? "Стало" : "Предлагаю"],
          slow.map(item => [item.name, money(item.price), money(item.price * (100 - discount) / 100)]))}
        ${done ? "" : "<p>Применить скидку к обоим товарам?</p>"}`,
      choices: done ? quickReply("next", "Что закончится за неделю?") :
        options("Скидка", "discount", [5, 10, 15].map(n => [n, n + " %"])) + confirm("Подтвердить цены"),
    };
  }

  function review(revised = false) {
    const done = state.review;
    const quote = revised ? "" : '<blockquote><b>Сумка · 2 из 5</b>«Заказывала чёрную сумку, а приехала синяя. Как теперь её вернуть?»</blockquote>';
    return {
      activity: done ? "Проверяю ответ в демо" : "Готовлю ответ покупателю",
      body: done ? `<p>Добавил ответ только в демо. Покупателю ничего не отправлял.</p><blockquote>${replies[state.tone]}</blockquote>`
        : `${quote}<p><b>${state.tone ? "Короткий ответ" : "Черновик ответа"}</b></p><p>${replies[state.tone]}</p>`,
      choices: done ? quickReply("next", "Что закончится за неделю?") :
        options("Ответ", "tone", [[0, "Подробно"], [1, "Коротко"]]) + confirm("Подтвердить ответ"),
    };
  }

  const scenarios = { profit, stock, price, review };

  // Completed turns are never re-rendered. Only the latest answer offers quick replies.
  function message(author) {
    const bubble = document.createElement("div");
    bubble.className = "demo-message " + author;
    const sender = document.createElement("span");
    sender.className = "demo-sender";
    sender.textContent = author === "outgoing" ? "Вы" : "Горо";
    const time = document.createElement("time");
    const now = new Date();
    time.dateTime = now.toISOString();
    time.textContent = now.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" });
    bubble.append(sender, time);
    return bubble;
  }

  let received, answered, preview;
  let playingSample = false;
  function stop() {
    preview?.disconnect();
    clearTimeout(received);
    clearTimeout(answered);
    playingSample = false;
    presence.textContent = idle;
    controls.style.minHeight = "";
    stage.removeAttribute("aria-busy");
    tasks.removeAttribute("aria-disabled");
  }

  function send(text, response, sample = false) {
    const fromControls = controls.contains(document.activeElement);
    if (fromControls) log.focus({ preventScroll: true });
    controls.style.minHeight = controls.offsetHeight + "px";
    controls.replaceChildren();
    for (const button of tasks.querySelectorAll("button")) {
      button.classList.toggle("current", button.dataset.task === state.task);
    }
    stage.setAttribute("aria-busy", "true");
    playingSample = sample;
    if (!sample) tasks.setAttribute("aria-disabled", "true");
    const request = message("outgoing");
    const prompt = document.createElement("p");
    prompt.textContent = text;
    request.insertBefore(prompt, request.lastChild);
    log.append(request);
    log.scrollTop = log.scrollHeight;
    if (!sample && matchMedia("(max-width: 759px)").matches) {
      stage.scrollIntoView({ block: "nearest" });
    }

    const typing = document.createElement("div");
    typing.className = "demo-message typing";
    typing.textContent = response.activity;
    typing.insertAdjacentHTML("beforeend", '<span aria-hidden="true"><i></i><i></i><i></i></span>');
    function receive() {
      request.classList.add("received");
      presence.textContent = "Печатает…";
      log.append(typing);
      log.scrollTop = log.scrollHeight;
    }
    function answer() {
      const bubble = message("incoming");
      const result = document.createElement("div");
      result.className = "demo-result";
      // Result and button markup use only the local fixtures and preset numeric options.
      result.innerHTML = response.body;
      bubble.insertBefore(result, bubble.lastChild);
      typing.replaceWith(bubble);
      controls.innerHTML = response.choices;
      stop();
      log.scrollTop = Math.min(log.scrollHeight - log.clientHeight, bubble.offsetTop - 10);
      if (fromControls && document.activeElement === log) {
        controls.querySelector("button").focus({ preventScroll: true });
      }
    }
    if (reducedMotion.matches) {
      receive();
      answer();
    } else {
      received = setTimeout(receive, 240);
      answered = setTimeout(answer, sample ? 1550 : 1150);
    }
  }

  function ask(button, sample = false) {
    // A visitor's first click always wins over the auto-played example.
    if (playingSample) {
      stop();
      log.replaceChildren();
    }
    if (stage.hasAttribute("aria-busy")) return;
    preview?.disconnect();
    state.task = button.dataset.task;
    if (state.task === "stock") state.horizon = defaults.horizon;
    send(button.textContent.trim(), scenarios[state.task](), sample);
  }

  tasks.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (button) ask(button);
  });

  controls.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (!button) return;
    const { choice, action } = button.dataset;
    const task = state.task;
    if (choice) {
      state[choice] = Number(button.value);
      const prompts = {
        discount: `Покажи цены со скидкой ${state.discount} %.`,
        horizon: `А что закончится за ${days(state.horizon)}?`,
        tone: state.tone ? "Сделай ответ короче." : "Давай подробнее.",
      };
      send(prompts[choice], scenarios[task](true));
    } else if (action === "next") {
      ask(tasks.querySelector('[data-task="stock"]'));
    } else if (action === "expenses" || action === "ads") {
      send(button.textContent, action === "expenses" ? expenses() : advertising());
    } else if (action === "cancelled") {
      const prices = task === "price";
      if (prices) state.discount = defaults.discount;
      else state.tone = defaults.tone;
      send(prices ? "Не меняй цены." : "Не отправляй ответ.", {
        activity: "Отменяю действие",
        body: prices ? "<p>Цены остались прежними.</p>" : "<p>Ответ не отправлен.</p>",
        choices: quickReply("draft", "Подготовить заново"),
      });
    } else if (action === "confirmed") {
      state[task] = true;
      send(task === "price" ? `Подтверждаю скидку ${state.discount} %.` : "Подтверждаю ответ.", scenarios[task]());
    } else if (action === "draft") {
      send(button.textContent, scenarios[task]());
    }
  });

  document.getElementById("demo-reset").addEventListener("click", () => {
    stop();
    state = { ...defaults };
    log.replaceChildren();
    controls.replaceChildren();
    tasks.querySelector(".current")?.classList.remove("current");
    const greeting = message("incoming");
    greeting.lastChild.insertAdjacentHTML("beforebegin", "<p>Начнём заново! Выберите любой из четырёх запросов.</p>");
    log.append(greeting);
  });

  tasks.hidden = false;
  stage.hidden = false;
  const first = tasks.querySelector('[data-task="profit"]');
  if ("IntersectionObserver" in window && !reducedMotion.matches) {
    preview = new IntersectionObserver(entries => {
      if (!log.childElementCount && entries.some(entry => entry.intersectionRatio >= 0.25)) ask(first, true);
    }, { threshold: 0.25 });
    preview.observe(stage);
  } else {
    ask(first, true);
  }
})();
