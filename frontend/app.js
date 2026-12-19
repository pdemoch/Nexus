const $ = (s) => document.querySelector(s);
const year = new Date().getFullYear() + 1;
const months = "Jan Fev Mar Abr Mai Jun Jul Ago Set Out Nov Dez".split(" ");
const stages = ["sources", "portfolio", "forecast", "budget", "approved"];
const labels = [
  "Dados de origem",
  "Portfólio",
  "Previsão",
  "Orçamento",
  "Aprovação",
];
const fmt = (v) =>
  Number(v).toLocaleString("pt-BR", { maximumFractionDigits: 6 });
const esc = (s) =>
  String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const sum = (values) => values.reduce((a, b) => a + Number(b), 0);
const nav = $("nav"),
  cycle = $("#cycle"),
  work = $("#work");
let state,
  step = 0,
  busy = false,
  dirty = false;
for (let y = year - 3; y <= year + 3; y++)
  cycle.add(new Option(y, y, false, y === year));
let target = year;
const leave = () => !dirty || confirm("Descartar alterações sem salvar?");
cycle.onchange = () => {
  if (!leave()) {
    cycle.value = target;
    return;
  }
  target = Number(cycle.value);
  state = null;
  work.replaceChildren();
  nav.replaceChildren();
  load();
};
$("#refresh").onclick = () => {
  if (leave()) load();
};
async function load(url = "/api/cycles/" + target, data) {
  if (busy) return;
  busy = true;
  $("#status").textContent = data
    ? "Processando os dados…"
    : "Carregando o ciclo…";
  $("#error").textContent = "";
  const controls = [...document.querySelectorAll("button,input,select")];
  controls.forEach((b) => (b.disabled = true));
  try {
    const response = await fetch(
      url,
      data
        ? {
            method: "POST",
            headers: {
              "X-Nexus": "desktop",
              ...(data instanceof FormData
                ? {}
                : { "Content-Type": "application/json" }),
            },
            body: data instanceof FormData ? data : JSON.stringify(data),
          }
        : {},
    );
    const result = await response.json();
    if (!response.ok)
      throw Error(
        typeof result.detail === "string"
          ? result.detail
          : "Confira os valores informados.",
      );
    state = result;
    step = state.items.length ? stages.indexOf(state.stage) : 0;
    dirty = false;
    render();
    $("#status").textContent =
      (data ? "Dados salvos. " : "") +
      "Ciclo " +
      target +
      " · Base " +
      (target - 1) +
      " · Revisão " +
      state.revision;
  } catch (e) {
    $("#error").textContent = e.message;
    $("#status").textContent = "Confira os dados antes de tentar novamente.";
  } finally {
    controls.forEach((b) => (b.disabled = false));
    busy = false;
  }
}
function table(headers, rows) {
  return (
    '<div class="table" role="region" aria-label="Dados do ciclo" tabindex="0"><table><thead><tr>' +
    headers.map((h) => "<th>" + h + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (r) => "<tr>" + r.map((v) => "<td>" + v + "</td>").join("") + "</tr>",
      )
      .join("") +
    "</tbody></table></div>"
  );
}
function action(text, callback) {
  const b = document.createElement("button");
  b.className = "primary";
  b.textContent = text;
  b.onclick = callback;
  work.append(b);
}
function send(fields) {
  return load("/api/cycles/" + target, { revision: state.revision, ...fields });
}
function render() {
  const editable = stages[step] === state.stage;
  const items = state.items;
  nav.replaceChildren();
  labels.forEach((label, i) => {
    const b = document.createElement("button");
    b.textContent = i + 1 + "   " + label;
    if (i === step) b.setAttribute("aria-current", "step");
    if (i > stages.indexOf(state.stage)) b.disabled = true;
    b.onclick = () => {
      if (leave()) {
        dirty = false;
        step = i;
        render();
      }
    };
    nav.append(b);
  });
  work.innerHTML = "<h2>" + labels[step] + "</h2>";
  if (step === 0) {
    work.innerHTML +=
      "<p>Carregue o histórico de " +
      (target - 1) +
      " para planejar " +
      target +
      ". O relatório 150 precisa cobrir os 12 meses.</p>";
    if (state.stage === "portfolio") {
      work.innerHTML +=
        '<article><h2>Histórico mensal por SKU</h2><p>O modelo inclui três produtos fictícios. Substitua as linhas pelos dados da empresa ou importe o exemplo para testar. Informe 0 nos meses sem vendas.</p><div class="row"><a href="/modelo.xlsx">Baixar modelo Excel</a><label>Planilha de vendas<input type="file" accept=".xlsx"></label><button id="upload" class="primary">Importar Excel</button></div></article>' +
        '<article><h2>API Gobi</h2><p>A execução é manual. O catálogo atualiza os nomes dos produtos. Vendas do site contam apenas para a seleção do portfólio.</p><div class="row"><label>Relatório<select id="report"><option value="152">152 · Cadastro de produtos</option><option value="150">150 · Pedidos</option><option value="629">629 · Site</option></select></label><label>Mês da base<select id="month">' +
        months
          .map((m, i) => '<option value="' + (i + 1) + '">' + m + "</option>")
          .join("") +
        '</select></label><button id="pull">Extrair da Gobi</button></div></article>';
      $("#upload").onclick = () => {
        const file = $("input[type=file]").files[0];
        if (!file) {
          $("#error").textContent = "Escolha uma planilha XLSX.";
          return;
        }
        if (!confirm("Substituir os volumes de todo o ano-base pelo Excel?"))
          return;
        const data = new FormData();
        data.append("file", file);
        load("/api/excel/" + target, data);
      };
      $("#pull").onclick = () => {
        const month = Number($("#month").value);
        const today = new Date();
        if (
          $("#report").value !== "152" &&
          new Date(target - 1, month, 1) > today
        ) {
          $("#error").textContent = "Selecione um mês já encerrado.";
          return;
        }
        if (
          confirm(
            "Consultar a API e atualizar a fonte selecionada? A primeira carga 629 substitui o total anual do site do Excel.",
          )
        )
          load(
            "/api/gobi/" + target + "/" + $("#report").value + "/" + month,
            {},
          );
      };
    }
    work.insertAdjacentHTML(
      "beforeend",
      state.loads.length
        ? table(
            ["Fonte", "Período", "SKUs"],
            state.loads.map((r) => [r.source, r.period, fmt(r.rows_count)]),
          )
        : "<p>Nenhuma carga para este ano-base.</p>",
    );
    return;
  }
  if (step === 1) {
    work.innerHTML +=
      "<p>Escolha os produtos com movimentação no ano-base. Após aprovar, a seleção fica congelada neste ciclo.</p>";
    if (state.missing.length)
      work.innerHTML +=
        '<p class="warn">Faltam cargas de pedidos em ' +
        state.missing.map((i) => months[i - 1]).join(", ") +
        ".</p>";
    if (!items.length) {
      work.innerHTML +=
        "<p>Sem produtos elegíveis. Confira os dados de origem.</p>";
      return;
    }
    work.innerHTML += table(
      ["Produto", "Segmento", "Categoria", "Pedidos", "Site"],
      items.map((r, i) => [
        "<label>" +
          (editable
            ? '<input type="checkbox" checked value="' + i + '">'
            : "") +
          esc(r.sku) +
          " · " +
          esc(r.label) +
          "</label>",
        esc(r.segment),
        esc(r.category),
        fmt(sum(Object.values(r.history))),
        fmt(r.site),
      ]),
    );
    if (editable && !state.missing.length)
      action("Aprovar portfólio", () => {
        if (confirm("Congelar o portfólio deste ciclo?"))
          send({
            skus: [...work.querySelectorAll(":checked")].map(
              (b) => items[b.value].sku,
            ),
          });
      });
  } else {
    const editing = step === 3 && editable;
    work.innerHTML +=
      "<p>" +
      (step === 2
        ? "Previsão sazonal inicial. Cada mês repete o volume de pedidos do mesmo mês do ano anterior. O site não é somado."
        : step === 4
          ? "Orçamento aprovado e bloqueado para edição."
          : "Ajuste as quantidades mensais antes da aprovação definitiva.") +
      "</p>";
    work.innerHTML += table(
      ["Produto", ...months, "Total"],
      items.map((r, i) => {
        const values =
          step === 2
            ? (r.forecast ??
              months.map(
                (_, j) => r.history[String(j + 1).padStart(2, "0")] ?? 0,
              ))
            : r.budget;
        return [
          esc(r.sku) + " · " + esc(r.label),
          ...values.map((v, j) =>
            editing
              ? '<input aria-label="' +
                esc(r.sku) +
                " " +
                months[j] +
                '" type="number" min="0" step="any" value="' +
                v +
                '">'
              : fmt(v),
          ),
          fmt(sum(values)),
        ];
      }),
    );
    if (step === 2 && editable)
      action("Gerar previsão e orçamento", () => send({}));
    if (editing) {
      const save = (approve) => {
        const rows = [...work.querySelectorAll("tbody tr")];
        if (
          [...work.querySelectorAll("input")].some(
            (el) => !el.value || !el.validity.valid,
          )
        ) {
          $("#error").textContent =
            "Preencha todos os volumes com números não negativos.";
          return;
        }
        if (approve && !confirm("Aprovar e bloquear os volumes deste ano?"))
          return;
        send({
          approve,
          values: Object.fromEntries(
            rows.map((tr, i) => [
              items[i].sku,
              [...tr.querySelectorAll("input")].map((el) => Number(el.value)),
            ]),
          ),
        });
      };
      action("Salvar ajustes", () => save(false));
      action("Aprovar orçamento", () => save(true));
    }
  }
  work.oninput = (e) => {
    dirty = true;
    if (e.target.type === "number") {
      const tr = e.target.closest("tr");
      tr.lastChild.textContent = fmt(
        sum([...tr.querySelectorAll("input")].map((el) => el.value)),
      );
    }
  };
}
load();
