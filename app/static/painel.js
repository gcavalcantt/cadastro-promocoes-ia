// Gráficos do painel (ECharts). Os dados vêm do servidor no bloco #dados-painel.
(function () {
  const fonte = document.getElementById("dados-painel");
  if (!fonte || typeof echarts === "undefined") return;
  const dados = JSON.parse(fonte.textContent);
  const css = getComputedStyle(document.documentElement);
  const cor = (nome) => css.getPropertyValue(nome).trim();
  const C = { ok: cor("--ok"), atencao: cor("--atencao"), erro: cor("--erro"), tinta: cor("--tinta"),
              suave: cor("--tinta-suave"), linha: cor("--linha"), acao: cor("--acao") };
  const texto = { fontFamily: "Barlow, 'Segoe UI', sans-serif", color: C.tinta };
  const graficos = [];
  const pct = (v) => `${Number(v).toFixed(1).replace(".", ",")}%`;

  function desenhar(id, opcoes, temDados) {
    const el = document.getElementById(id);
    if (!el) return;
    if (!temDados) { el.innerHTML = '<p class="vazio">Sem dados com esses filtros.</p>'; return; }
    const g = echarts.init(el, null, { renderer: "svg" });
    g.setOption(Object.assign({ textStyle: texto, animation: false,
      grid: { left: 8, right: 24, top: 16, bottom: 8, containLabel: true } }, opcoes));
    graficos.push(g);
  }

  function barrasHorizontais(id, itens, corBarra) {
    const ordenados = [...itens].sort((a, b) => a.linhas - b.linhas);
    desenhar(id, {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      xAxis: { type: "value", minInterval: 1, splitLine: { lineStyle: { color: C.linha } } },
      yAxis: { type: "category", data: ordenados.map((m) => m.nome), axisTick: { show: false } },
      series: [{ type: "bar", data: ordenados.map((m) => m.linhas), itemStyle: { color: corBarra },
                 label: { show: true, position: "right", color: C.tinta } }],
    }, itens.length > 0);
  }

  barrasHorizontais("g-rejeicoes", dados.motivos.filter((m) => m.severidade === "rejeicao"), C.erro);
  barrasHorizontais("g-revisoes", dados.motivos.filter((m) => m.severidade === "revisao"), C.atencao);

  const lotes = dados.por_lote;
  desenhar("g-lotes", {
    legend: { top: 0, left: 0 },
    grid: { left: 8, right: 16, top: 48, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", valueFormatter: (v) => v },
    xAxis: { type: "category", data: lotes.map((l) => l.lote_codigo) },
    yAxis: [
      { type: "value", minInterval: 1, splitLine: { lineStyle: { color: C.linha } } },
      { type: "value", max: 100, axisLabel: { formatter: "{value}%" }, splitLine: { show: false } },
    ],
    series: [
      { name: "Cadastradas", type: "bar", stack: "t", data: lotes.map((l) => l.cadastradas), itemStyle: { color: C.ok } },
      { name: "Em revisão", type: "bar", stack: "t", data: lotes.map((l) => l.revisao), itemStyle: { color: C.atencao } },
      { name: "Rejeitadas", type: "bar", stack: "t", data: lotes.map((l) => l.rejeitadas), itemStyle: { color: C.erro } },
      { name: "Taxa de rejeição", type: "line", yAxisIndex: 1, z: 10, data: lotes.map((l) => l.taxa_rejeicao),
        itemStyle: { color: C.tinta }, tooltip: { valueFormatter: pct },
        markLine: { symbol: "none", lineStyle: { type: "dashed", color: C.erro },
                    label: { formatter: `alerta ${pct(dados.limite_alerta)}`, color: C.erro, position: "insideEndTop",
                             backgroundColor: "rgba(255,255,255,.85)", padding: [2, 4] },
                    data: [{ yAxis: dados.limite_alerta }] } },
    ],
  }, lotes.length > 0);

  const filiais = dados.por_filial;
  desenhar("g-filiais", {
    legend: { top: 0, left: 0 },
    grid: { left: 8, right: 16, top: 40, bottom: 8, containLabel: true },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    xAxis: { type: "category", data: filiais.map((f) => f.cod_filial), axisLabel: { interval: 0 } },
    yAxis: { type: "value", minInterval: 1, splitLine: { lineStyle: { color: C.linha } } },
    series: [
      { name: "Rejeitadas", type: "bar", stack: "p", data: filiais.map((f) => f.rejeitadas), itemStyle: { color: C.erro } },
      { name: "Em revisão", type: "bar", stack: "p", data: filiais.map((f) => f.revisao), itemStyle: { color: C.atencao } },
    ],
  }, filiais.length > 0);

  const categorias = [...dados.por_categoria].sort((a, b) => a.desconto_medio - b.desconto_medio);
  desenhar("g-categorias", {
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, valueFormatter: pct },
    xAxis: { type: "value", axisLabel: { formatter: "{value}%" }, splitLine: { lineStyle: { color: C.linha } } },
    yAxis: { type: "category", data: categorias.map((c) => c.categoria), axisTick: { show: false } },
    series: [{ type: "bar", data: categorias.map((c) => Number(c.desconto_medio)), itemStyle: { color: C.acao },
               label: { show: true, position: "right", formatter: (p) => pct(p.value), color: C.tinta } }],
  }, categorias.length > 0);

  window.addEventListener("resize", () => graficos.forEach((g) => g.resize()));
})();
