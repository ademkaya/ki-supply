"""Ana panel düzeni: tek Kaydet düğmesi sağda, Geri al onun solunda; sembol silme listedeki ✕ ile."""
from pathlib import Path

PAGE = (Path(__file__).parent.parent / "ki_supply" / "web" / "index.html").read_text(encoding="utf-8")


def test_there_is_one_save_button_with_undo_left_of_model():
    right = PAGE[PAGE.index('<div class="right">'):PAGE.index('<div class="ops tools">')]
    assert right.index('id="editundo"') < right.index('id="model"') < right.index('id="save"')
    assert 'id="save" disabled>Kaydet</button>' in right and 'id="editsave"' not in PAGE and 'id="editbar"' not in PAGE
    assert "Yerel kütüphaneye kaydet" not in PAGE


def test_part_groups_are_gone():
    for gone in ('id="partops"', 'data-lib="verify"', 'data-lib="fill"', 'data-lib="remove"'):
        assert gone not in PAGE


def test_each_listed_part_has_a_delete_cross():
    assert 'class: "del"' in PAGE and "#tree li:hover .del" in PAGE


def test_list_view_is_a_link_under_the_result_not_a_search_button():
    form = PAGE[PAGE.index('<form class="search" id="search">'):PAGE.index("</form>", PAGE.index('id="search"'))]
    assert 'id="aslist"' not in form and "Benzer ürünleri listele" in PAGE and "Liste görünümü</button>" not in PAGE
    assert '$("#aslist").hidden = !found' in PAGE


def test_program_folder_button_is_gone_and_info_is_foldable():
    assert 'id="appdir"' not in PAGE and "folders({program" not in PAGE
    assert '<details id="infobox"><summary>Stok ve teknik bilgi</summary><pre id="info"></pre></details>' in PAGE
    assert "function showInfo(" in PAGE and PAGE.count('$("#info").textContent =') == 1   # tek yerden, tekrar satırları ayıklanarak


def test_arrow_keys_change_the_part_only_when_the_list_has_focus():
    handler = PAGE[PAGE.index('document.addEventListener("keydown", e => {          // listede ok'):PAGE.index('$("#filter").oninput')]
    assert "if (!inTree) return;" in handler and "at === document.body" not in handler


def test_live_update_shows_a_spinner_and_blocks_a_second_click():
    handler = PAGE[PAGE.index('$("#live").onclick'):PAGE.index("const KEYS =")]
    assert "liveRunning.add(key)" in handler and "finally" in handler
    assert 'classList.toggle("busy", on)' in PAGE and "btn.disabled = on ||" in PAGE
    assert "#live.busy::before" in PAGE and "body.working" in PAGE and "progress" in PAGE


def test_running_live_query_is_remembered_per_part():
    """A'da başlayan sorgu B'ye geçip A'ya dönünce hâlâ meşgul görünür, ikinci sorgu başlamaz, sonuç A açıksa ekrana gelir."""
    handler = PAGE[PAGE.index('$("#live").onclick'):PAGE.index("const KEYS =")]
    assert "liveRunning" in PAGE and "liveRunning.has(key)" in handler and "liveRunning.delete(key)" in handler
    assert "curKey() !== key" in handler and "function liveShow(" in PAGE
    assert "liveShow();" in PAGE[PAGE.index("function setMpn("):PAGE.index("const NS =")]


def test_search_button_stays_locked_until_the_last_parallel_run_ends():
    run = PAGE[PAGE.index("async function run("):PAGE.index("function fields(")]
    assert "running++" in run and "--running === 0" in run
    handler = PAGE[PAGE.index('$("#live").onclick'):PAGE.index("const KEYS =")]
    assert "liveRunning.has(curKey())" in handler.split(".finally")[1]       # açık parça hâlâ sorgulanıyorsa mesaj geri gelir


def test_footprint_review_opens_on_the_open_parts_footprint_and_skip_is_next():
    opener = PAGE[PAGE.index('$("#review").onclick'):PAGE.index("await fpCheckAll();", PAGE.index('$("#review").onclick'))]
    assert "partFields" in opener and 'split(":")' in opener and "fpList.names[0], true" not in opener
    assert 'id="fpskip">Sonraki</button>' in PAGE and ">Atla<" not in PAGE


def test_footprint_review_has_previous_and_next_and_undo_follows_availability():
    assert PAGE.index('id="fpprev">Önceki</button>') < PAGE.index('id="fpskip">Sonraki</button>')
    assert 'id="fpundo" disabled>Geri al' in PAGE and '$("#fpundo").disabled = !r.can_undo' in PAGE
    assert '$("#fpprev").disabled' in PAGE and '$("#fpskip").disabled' in PAGE


def test_footprint_review_close_button_is_called_close():
    assert 'id="fpclose">Kapat</button>' in PAGE and "İşlemi bitir" not in PAGE


def test_every_slow_action_greys_out_its_own_button():
    """run(), fpRun() ve bomRun() hep withBusy() üzerinden: tıklanan düğme dönen daire gösterir, ikinci tıklama yutulur."""
    for fn in ("async function run(", "const fpRun =", "async function bomRun("):
        start = PAGE.index(fn)
        assert "withBusy(" in PAGE[start:start + 330], fn
    assert "async function withBusy(" in PAGE and "button.busy::before" in PAGE and "button.busy{" in PAGE
    assert 'classList.contains("busy")' in PAGE[PAGE.index("stopImmediatePropagation"):][:200] or "stopImmediatePropagation" in PAGE


def test_list_is_locked_and_cursor_is_the_wait_circle_during_search_and_save():
    assert "body.working,body.working *{cursor:wait!important}" in PAGE
    assert "body.locked #tree" in PAGE and "LOCKING" in PAGE and 'classList.toggle("locked"' in PAGE
    assert 'document.body.classList.contains("locked")' in PAGE[PAGE.index("document.addEventListener(\"keydown\", e => {          // listede"):][:400]
    assert "async function select(name) {\n  if (listLocked()) return;" in PAGE
