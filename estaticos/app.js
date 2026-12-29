const sinTildes = (t) => t.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

for (const lista of document.querySelectorAll("[data-lista]")) {
  const boton = lista.querySelector(".mas");
  if (!lista.querySelector("[data-extra]")) continue;
  boton.hidden = false;
  boton.addEventListener("click", () => {
    const primera = lista.querySelector("[data-extra]");
    lista.dataset.todo = "";
    boton.hidden = true;
    primera.tabIndex = -1;
    primera.focus();
  });
}

const entidades = document.querySelector("#entidades");
const filas = [...entidades.querySelectorAll("tbody tr")].map((tr) => [tr, sinTildes(tr.cells[0].textContent)]);
const vacio = entidades.querySelector(".vacio");
const boton = entidades.querySelector(".mas");

document.querySelector("#buscar").addEventListener("input", (e) => {
  const texto = sinTildes(e.target.value.trim());
  let visibles = 0;
  for (const [tr, nombre] of filas) {
    tr.hidden = !nombre.includes(texto);
    visibles += !tr.hidden;
  }
  entidades.toggleAttribute("data-busca", texto !== "");
  boton.hidden = texto !== "" || "todo" in entidades.dataset || filas.every(([tr]) => !("extra" in tr.dataset));
  vacio.hidden = visibles > 0;
  vacio.textContent = visibles ? "" : "No encontré esa entidad. Quizá firmó menos de 50 contratos en alguno de los dos años.";
});
