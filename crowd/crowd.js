const $ = id => document.getElementById(id);
function count() {
  const share = +$("share").value, per = +$("per").value;
  $("shareOut").textContent = share + "%";
  $("perOut").textContent = per.toFixed(1);
  $("people").textContent = (Math.round(460283 * share / 100 / per * 1.15 / 1000) * 1000).toLocaleString("en-US");
}
$("share").addEventListener("input", count);
$("per").addEventListener("input", count);
$("calc").hidden = false;
count();
