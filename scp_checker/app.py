"""
scp_checker/app.py

SCPランクチェッカー - Streamlit エントリポイント（薄い UI 層）。
ロジックは src/scp_checker/scp_checker.py（features 層）に委譲する。
ファイル読み込みは src/esal/ に委譲する。
例外の捕捉と画面表示はこの層に集約する。
"""

import html
import importlib
import sys
from pathlib import Path
from typing import Any

import streamlit as st

# streamlit run はこの app.py があるフォルダ（scp_checker/）を起点に import を探すため、
# 1つ上のプロジェクトルート（src/ がある場所）を import 経路に加える。
# Path(__file__) 基準で解決するので、どこから起動しても・Streamlit Cloud でも動く。
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import src.scp_checker.scp_checker as _scp_logic  # noqa: E402

# Streamlit Cloud のホットリロード時に ../src/ 配下の旧モジュールが sys.modules に
# 残ったまま app.py だけ再実行されるケースに備え、新関数が未定義なら再読み込みする
if not hasattr(_scp_logic, "resolve_pokemon_name"):
    importlib.reload(_scp_logic)

from src.esal.pokedex_reader import load_pokedex_full  # noqa: E402
from src.esal.scp_checker_reader import load_rank_checker_template  # noqa: E402
from src.scp_checker.scp_checker import (  # noqa: E402
    apply_bulk_replace,
    assign_recommend_tags,
    calculate_results,
    format_output,
    parse_rank_input,
    resolve_pokemon_name,
)

# 外部仕様で決まる固定選択肢とフォーム UI 調整用 CSS（仕様書 2-1・4 章 Rev1.3〜Rev1.6）
_LEAGUE_CHOICES: list[str] = ["S", "H", "M"]
_IV_FIELDS: tuple[tuple[str, str], ...] = (
    ("form_iv_a", "攻撃IV"),
    ("form_iv_d", "防御IV"),
    ("form_iv_h", "HP IV"),
)
_IV_KEYPAD_ROWS: tuple[tuple[int, ...], ...] = (
    (0, 1, 2, 3),
    (4, 5, 6, 7),
    (8, 9, 10, 11),
    (12, 13, 14, 15),
)
# おすすめタグの固定並び順（仕様書 5-2 章：SCP 閾値が高いグループを左から）
_TAG_ORDER: tuple[str, ...] = (
    "★SCP最大",
    "★SCP重視1位",
    "★SCP重視2位",
    "★バランス1位",
    "★バランス2位",
    "★攻撃重視1位",
    "★攻撃重視2位",
)
_MAX_NAME_CANDIDATES: int = 10

# st.container(key=...) で付与される .st-key-<key> クラスにスコープを限定し、
# ①モバイル縦画面での横並び維持（ポケモン名＋リーグ・IV現在値・共有キーパッド・クリアボタン幅調整）
# ②操作ボタンの色分け（追加：緑系、計算実行：青系、リストをクリア：赤系）
# のみを適用する。ページ全体への波及を防ぐため対象を絞っている。
_FORM_UI_CSS = """
<style>
.st-key-pokemon_league_row [data-testid="stHorizontalBlock"],
.st-key-iv_inputs_row [data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
    gap: 0.5rem;
}
.st-key-iv_keypad_grid [data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
    gap: 0.4rem;
}
.st-key-iv_keypad_grid [data-testid="stVerticalBlock"] {
    gap: 0.4rem;
}
.st-key-clear_btn_container [data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
}
.st-key-pokemon_league_row [data-testid="stColumn"],
.st-key-pokemon_league_row [data-testid="column"],
.st-key-iv_inputs_row [data-testid="stColumn"],
.st-key-iv_inputs_row [data-testid="column"],
.st-key-iv_keypad_grid [data-testid="stColumn"],
.st-key-iv_keypad_grid [data-testid="column"],
.st-key-clear_btn_container [data-testid="stColumn"],
.st-key-clear_btn_container [data-testid="column"] {
    min-width: 0 !important;
    width: auto !important;
}
.st-key-pokemon_league_row [data-testid="stHorizontalBlock"]
    > [data-testid="stColumn"]:nth-child(1),
.st-key-pokemon_league_row [data-testid="stHorizontalBlock"]
    > [data-testid="column"]:nth-child(1) {
    flex: 3 1 0 !important;
}
.st-key-pokemon_league_row [data-testid="stHorizontalBlock"]
    > [data-testid="stColumn"]:nth-child(2),
.st-key-pokemon_league_row [data-testid="stHorizontalBlock"]
    > [data-testid="column"]:nth-child(2) {
    flex: 1 1 0 !important;
}
.st-key-iv_inputs_row [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
.st-key-iv_inputs_row [data-testid="stHorizontalBlock"] > [data-testid="column"],
.st-key-iv_keypad_grid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
.st-key-iv_keypad_grid [data-testid="stHorizontalBlock"] > [data-testid="column"] {
    flex: 1 1 0 !important;
}
.st-key-clear_btn_container [data-testid="stHorizontalBlock"]
    > [data-testid="stColumn"]:nth-child(1),
.st-key-clear_btn_container [data-testid="stHorizontalBlock"]
    > [data-testid="column"]:nth-child(1) {
    flex: 3 1 0 !important;
    max-width: 320px !important;
}
.st-key-clear_btn_container [data-testid="stHorizontalBlock"]
    > [data-testid="stColumn"]:nth-child(2),
.st-key-clear_btn_container [data-testid="stHorizontalBlock"]
    > [data-testid="column"]:nth-child(2) {
    flex: 2 1 0 !important;
}

/* 「追加」ボタン：緑系（数字キーパッドと明確に区別する） */
.st-key-add_btn_container button {
    background-color: #2e7d32 !important;
    border-color: #2e7d32 !important;
    color: #ffffff !important;
}
.st-key-add_btn_container button:hover {
    background-color: #1b5e20 !important;
    border-color: #1b5e20 !important;
    color: #ffffff !important;
}
.st-key-add_btn_container button:active {
    background-color: #144a18 !important;
    border-color: #144a18 !important;
    color: #ffffff !important;
}
.st-key-add_btn_container button:focus:not(:active) {
    background-color: #2e7d32 !important;
    border-color: #1b5e20 !important;
    color: #ffffff !important;
    box-shadow: 0 0 0 0.2rem rgba(46, 125, 50, 0.35) !important;
}
.st-key-add_btn_container button p {
    color: #ffffff !important;
    font-weight: 600 !important;
}

/* 「計算実行」ボタン：青系 */
.st-key-calc_btn_container button {
    background-color: #1565c0 !important;
    border-color: #1565c0 !important;
    color: #ffffff !important;
}
.st-key-calc_btn_container button:hover {
    background-color: #0d47a1 !important;
    border-color: #0d47a1 !important;
    color: #ffffff !important;
}
.st-key-calc_btn_container button:active {
    background-color: #0a3880 !important;
    border-color: #0a3880 !important;
    color: #ffffff !important;
}
.st-key-calc_btn_container button:focus:not(:active) {
    background-color: #1565c0 !important;
    border-color: #0d47a1 !important;
    color: #ffffff !important;
    box-shadow: 0 0 0 0.2rem rgba(21, 101, 192, 0.35) !important;
}
.st-key-calc_btn_container button p {
    color: #ffffff !important;
    font-weight: 600 !important;
}

/* 「リストをクリア」ボタン：赤系（削除操作と明確に分かる色） */
.st-key-clear_btn_container button {
    background-color: #c62828 !important;
    border-color: #c62828 !important;
    color: #ffffff !important;
}
.st-key-clear_btn_container button:hover {
    background-color: #9b1c1c !important;
    border-color: #9b1c1c !important;
    color: #ffffff !important;
}
.st-key-clear_btn_container button:active {
    background-color: #7f1d1d !important;
    border-color: #7f1d1d !important;
    color: #ffffff !important;
}
.st-key-clear_btn_container button:focus:not(:active) {
    background-color: #c62828 !important;
    border-color: #9b1c1c !important;
    color: #ffffff !important;
    box-shadow: 0 0 0 0.2rem rgba(198, 40, 40, 0.35) !important;
}
.st-key-clear_btn_container button p {
    color: #ffffff !important;
    font-weight: 600 !important;
}

/* 追加済みリスト（Rev1.8）：左固定の削除ボタン（✕）＋右側の横スクロール等幅テーブル */
.st-key-added_list_area {
    --scp-header-h: 32px;
    --scp-row-h: 36px;
}
.st-key-added_list_area [data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
    align-items: flex-start !important;
    gap: 0.35rem !important;
}
.st-key-added_list_area [data-testid="stColumn"] [data-testid="stVerticalBlock"],
.st-key-added_list_area [data-testid="column"] [data-testid="stVerticalBlock"] {
    gap: 0 !important;
    row-gap: 0 !important;
    padding: 0 !important;
    margin: 0 !important;
}
.st-key-added_list_area [data-testid="stColumn"] [data-testid="stElementContainer"],
.st-key-added_list_area [data-testid="column"] [data-testid="stElementContainer"],
.st-key-added_list_area [data-testid="stColumn"] [data-testid="stHtml"],
.st-key-added_list_area [data-testid="column"] [data-testid="stHtml"] {
    margin: 0 !important;
    padding: 0 !important;
}
.st-key-added_list_area [data-testid="stHorizontalBlock"]
    > [data-testid="stColumn"]:nth-child(1),
.st-key-added_list_area [data-testid="stHorizontalBlock"]
    > [data-testid="column"]:nth-child(1) {
    flex: 0 0 38px !important;
    min-width: 38px !important;
    max-width: 38px !important;
    width: 38px !important;
    padding: 0 !important;
}
.st-key-added_list_area [data-testid="stHorizontalBlock"]
    > [data-testid="stColumn"]:nth-child(1) [data-testid="stElementContainer"],
.st-key-added_list_area [data-testid="stHorizontalBlock"]
    > [data-testid="column"]:nth-child(1) [data-testid="stElementContainer"],
.st-key-added_list_area [data-testid="stHorizontalBlock"]
    > [data-testid="stColumn"]:nth-child(1) [data-testid="stHtml"],
.st-key-added_list_area [data-testid="stHorizontalBlock"]
    > [data-testid="column"]:nth-child(1) [data-testid="stHtml"] {
    line-height: 0 !important;
}
.st-key-added_list_area [data-testid="stElementContainer"]:has(.scp-del-header-spacer) {
    height: var(--scp-header-h) !important;
    min-height: var(--scp-header-h) !important;
    max-height: var(--scp-header-h) !important;
    overflow: hidden !important;
}
.scp-del-header-spacer {
    display: block !important;
    height: var(--scp-header-h) !important;
    box-sizing: border-box !important;
    margin: 0 !important;
    padding: 0 !important;
}
.st-key-added_list_area [data-testid="stElementContainer"]:has([data-testid="stButton"]) {
    height: var(--scp-row-h) !important;
    min-height: var(--scp-row-h) !important;
    max-height: var(--scp-row-h) !important;
    overflow: hidden !important;
}
.st-key-added_list_area [data-testid="stButton"] {
    height: var(--scp-row-h) !important;
    min-height: var(--scp-row-h) !important;
    max-height: var(--scp-row-h) !important;
    box-sizing: border-box !important;
    display: flex !important;
    align-items: center !important;
    justify-content: center !important;
    margin: 0 !important;
    padding: 0 !important;
}
.st-key-added_list_area [data-testid="stButton"] button {
    height: 28px !important;
    min-height: 28px !important;
    max-height: 28px !important;
    width: 32px !important;
    min-width: 32px !important;
    padding: 0 !important;
    margin: 0 !important;
    line-height: 1 !important;
    font-size: 13px !important;
    box-sizing: border-box !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
}
.st-key-added_list_area [data-testid="stButton"] button p {
    margin: 0 !important;
    line-height: 1 !important;
    font-size: 13px !important;
}
.st-key-added_list_area [data-testid="stHorizontalBlock"]
    > [data-testid="stColumn"]:nth-child(2),
.st-key-added_list_area [data-testid="stHorizontalBlock"]
    > [data-testid="column"]:nth-child(2) {
    flex: 1 1 auto !important;
    min-width: 0 !important;
    width: auto !important;
    padding: 0 !important;
}
.scp-scroll-wrap {
    width: 100% !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch;
    margin: 0 !important;
    padding: 0 !important;
}
.scp-table {
    border-collapse: separate !important;
    border-spacing: 0 !important;
    width: max-content !important;
    min-width: 100% !important;
    margin: 0 !important;
    padding: 0 !important;
    border: 0 !important;
    font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace !important;
    font-size: 13px !important;
    font-variant-numeric: tabular-nums !important;
}
.scp-table thead tr {
    height: var(--scp-header-h) !important;
}
.scp-table thead th {
    height: var(--scp-header-h) !important;
    line-height: 31px !important;
    padding: 0 10px !important;
    margin: 0 !important;
    box-sizing: border-box !important;
    border: 0 !important;
    border-bottom: 1px solid rgba(128, 128, 128, 0.45) !important;
    white-space: nowrap !important;
    font-weight: 700 !important;
    font-size: 12px !important;
    opacity: 0.85;
    vertical-align: middle !important;
}
.scp-table tbody tr {
    height: var(--scp-row-h) !important;
}
.scp-table tbody td {
    height: var(--scp-row-h) !important;
    line-height: 35px !important;
    padding: 0 10px !important;
    margin: 0 !important;
    box-sizing: border-box !important;
    border: 0 !important;
    border-bottom: 1px solid rgba(128, 128, 128, 0.2) !important;
    white-space: nowrap !important;
    vertical-align: middle !important;
}
.scp-table th:first-child,
.scp-table td:first-child {
    padding-left: 4px !important;
}
.scp-col-left {
    text-align: left !important;
}
.scp-col-num {
    text-align: right !important;
}
.scp-col-rank {
    font-weight: 700 !important;
}
.scp-col-tags {
    padding-left: 14px !important;
}
.scp-tag {
    display: inline-block !important;
    white-space: nowrap !important;
    font-size: 12px !important;
    font-weight: 600 !important;
    line-height: 1.25 !important;
    padding: 2px 6px !important;
    margin-right: 4px !important;
    border-radius: 4px !important;
    vertical-align: middle !important;
    background-color: rgba(245, 158, 11, 0.18);
    border: 1px solid rgba(245, 158, 11, 0.45);
}
.scp-tag:last-child {
    margin-right: 0 !important;
}
.scp-tag-rb {
    background-color: rgba(139, 92, 246, 0.18);
    border-color: rgba(139, 92, 246, 0.45);
}

/* ポケモン名候補ボタン群（Rev1.11）：スマホ縦画面でも2列横並び・省スペースで表示 */
.st-key-form_name_candidates [data-testid="stVerticalBlock"],
.st-key-replace_to_candidates [data-testid="stVerticalBlock"] {
    gap: 0.35rem;
}
.st-key-form_name_candidates [data-testid="stHorizontalBlock"],
.st-key-replace_to_candidates [data-testid="stHorizontalBlock"] {
    flex-wrap: nowrap !important;
    gap: 0.4rem !important;
}
.st-key-form_name_candidates [data-testid="stColumn"],
.st-key-form_name_candidates [data-testid="column"],
.st-key-replace_to_candidates [data-testid="stColumn"],
.st-key-replace_to_candidates [data-testid="column"] {
    flex: 1 1 0 !important;
    min-width: 0 !important;
    width: auto !important;
}
</style>
"""

# ============================================================
# ページ設定
# ============================================================
st.set_page_config(
    page_title="SCPランクチェッカー",
    page_icon="🎮",
    layout="wide",  # 画面幅いっぱいに表示（仕様書 9-1 章）
)
st.title("🎮 SCPランクチェッカー")

# ============================================================
# 起動時データ読み込み（@st.cache_data でセッション内キャッシュ）
# エラーが出た時点で画面にエラーを表示し、以降の処理を停止する
# ============================================================


@st.cache_data
def _cached_load_pokedex() -> dict:
    return load_pokedex_full()


@st.cache_data
def _cached_load_template() -> bytes:
    return load_rank_checker_template()


try:
    _pokedex = _cached_load_pokedex()
except FileNotFoundError as e:
    # load_pokedex_full は open() を直接呼ぶため、e.filename にパスが入る
    path = e.filename if e.filename else str(e)
    st.error(f"pokedex_numbers.txt が見つかりません: {path}")
    st.stop()

try:
    _template_bytes = _cached_load_template()
except FileNotFoundError as e:
    # load_rank_checker_template は仕様書文言のメッセージを raise する
    st.error(str(e))
    st.stop()

st.success(f"図鑑データ読み込み済み（{len(_pokedex)}種）")

# ============================================================
# Session state 初期化
# ============================================================
# ポケモン名・リーグ・シャドウはウィジェット key とは別の永続キーで保持し、
# ウィジェット key（form_*_widget）と同期する。
# 追加・削除を on_click コールバックで完結させて途中の st.rerun() を排することで、
# 「追加」押下時も入力状態を確実に維持し、「リストをクリア」押下時のみ全項目を初期化する。
if "form_requests" not in st.session_state:
    st.session_state.form_requests = []
if "form_name" not in st.session_state:
    st.session_state.form_name = ""
if "form_league" not in st.session_state:
    st.session_state.form_league = "S"
if "form_shadow" not in st.session_state:
    st.session_state.form_shadow = False
if "form_add_error" not in st.session_state:
    st.session_state.form_add_error = None
if "form_add_notice" not in st.session_state:
    st.session_state.form_add_notice = None
# 候補ボタンタップ直後に同名の再検索で候補が再出現するループを防ぐための確定済み文字列
if "form_cand_dismissed_for" not in st.session_state:
    st.session_state.form_cand_dismissed_for = None
if "replace_to_cand_dismissed_for" not in st.session_state:
    st.session_state.replace_to_cand_dismissed_for = None
# IV 3項目の現在値（None = 未入力）と現在の入力対象カーソル（0:攻撃 / 1:防御 / 2:HP）
if "form_iv_a" not in st.session_state:
    st.session_state.form_iv_a = None
if "form_iv_d" not in st.session_state:
    st.session_state.form_iv_d = None
if "form_iv_h" not in st.session_state:
    st.session_state.form_iv_h = None
if "form_iv_target" not in st.session_state:
    st.session_state.form_iv_target = 0
# フォーム入力モードの計算結果保持（追加済みリスト右側＋下部詳細テーブルの同時表示用：Rev1.7）
if "form_calc_rows" not in st.session_state:
    st.session_state.form_calc_rows = None
if "form_calc_tag_map" not in st.session_state:
    st.session_state.form_calc_tag_map = None
if "form_calc_output" not in st.session_state:
    st.session_state.form_calc_output = None
# 一括置換パネルのクリア回数カウンタ（st.expander の key に使い、クリア時に確実に折りたたむ）
if "replace_expander_rev" not in st.session_state:
    st.session_state.replace_expander_rev = 0


def _clear_form_calc_results() -> None:
    """フォーム入力モードで保持中の計算結果をクリアし、未計算状態へ戻す。"""
    st.session_state.form_calc_rows = None
    st.session_state.form_calc_tag_map = None
    st.session_state.form_calc_output = None


def _sync_form_inputs() -> None:
    """ポケモン名・リーグ・シャドウのウィジェット値を永続キーへ同期し、一意一致時は正規化する。"""
    if "form_name_widget" in st.session_state:
        raw_name: str = st.session_state.form_name_widget
        if raw_name.strip():
            canonical, has_s, _ = resolve_pokemon_name(raw_name, _pokedex, _MAX_NAME_CANDIDATES)
            if canonical is not None:
                corrected = f"S{canonical}" if has_s else canonical
                st.session_state.form_name_widget = corrected
                raw_name = corrected
        st.session_state.form_name = raw_name
    if "form_league_widget" in st.session_state:
        st.session_state.form_league = st.session_state.form_league_widget
    if "form_shadow_widget" in st.session_state:
        st.session_state.form_shadow = st.session_state.form_shadow_widget


def _on_change_form_name() -> None:
    """ポケモン名入力欄の変更時：候補の非表示ロックを解除し、正規化・同期する。"""
    st.session_state.form_cand_dismissed_for = None
    _sync_form_inputs()


def _select_form_candidate(candidate_name: str, has_s_prefix: bool) -> None:
    """ポケモン名入力欄の候補ボタン押下時：正式表記をセットして候補を閉じる。"""
    selected = f"S{candidate_name}" if has_s_prefix else candidate_name
    st.session_state.form_name = selected
    st.session_state.form_name_widget = selected
    st.session_state.form_cand_dismissed_for = selected
    st.session_state.form_add_error = None
    st.session_state.form_add_notice = None


def _normalize_replace_name_to() -> None:
    """一括置換の置換後ポケモン名入力確定時：候補ロック解除し、一致すれば正式表記へ補正。"""
    st.session_state.replace_to_cand_dismissed_for = None
    raw_to: str = st.session_state.get("replace_name_to", "")
    if raw_to.strip():
        canonical, has_s, _ = resolve_pokemon_name(raw_to, _pokedex, _MAX_NAME_CANDIDATES)
        if canonical is not None:
            st.session_state.replace_name_to = f"S{canonical}" if has_s else canonical


def _select_replace_to_candidate(candidate_name: str, has_s_prefix: bool) -> None:
    """一括置換（置換後）の候補ボタン押下時：正式表記をセットして候補を閉じる。"""
    selected = f"S{candidate_name}" if has_s_prefix else candidate_name
    st.session_state.replace_name_to = selected
    st.session_state.replace_to_cand_dismissed_for = selected


def _render_candidate_buttons(
    candidates: list[str],
    has_s_prefix: bool,
    container_key: str,
    key_prefix: str,
    caption: str,
    on_select: Any,
) -> None:
    """部分一致候補を2列グリッドのボタンとして表示する（1タップで入力欄へセット）。"""
    with st.container(key=container_key):
        st.caption(caption)
        for row_start in range(0, len(candidates), 2):
            row_items = candidates[row_start : row_start + 2]
            cols = st.columns(2)
            for col_idx, cand in enumerate(row_items):
                label = f"S{cand}" if has_s_prefix else cand
                with cols[col_idx]:
                    st.button(
                        label,
                        key=f"{key_prefix}_{row_start + col_idx}",
                        width="stretch",
                        on_click=on_select,
                        args=(cand, has_s_prefix),
                    )


def _reset_iv_inputs() -> None:
    """IV 3項目の入力値（未入力）と入力対象カーソル（攻撃IV）を初期状態に戻す。"""
    st.session_state.form_iv_a = None
    st.session_state.form_iv_d = None
    st.session_state.form_iv_h = None
    st.session_state.form_iv_target = 0


def _add_form_entry() -> None:
    """「追加」ボタン押下時：検証後にリストへ追加し、IV3項目とカーソルのみ初期化する。"""
    _sync_form_inputs()
    raw_name = st.session_state.form_name.strip()
    league = st.session_state.form_league
    iv_a = st.session_state.form_iv_a
    iv_d = st.session_state.form_iv_d
    iv_h = st.session_state.form_iv_h

    if not raw_name:
        st.session_state.form_add_error = "ポケモン名を入力してください。"
        st.session_state.form_add_notice = None
        return
    if iv_a is None or iv_d is None or iv_h is None:
        st.session_state.form_add_error = "未入力のIVがあります"
        st.session_state.form_add_notice = None
        return

    # 表記ゆれ自動正規化とマスタ照合（仕様書 2-1 章 Rev1.11）
    canonical_base, has_s_prefix, candidates = resolve_pokemon_name(
        raw_name, _pokedex, _MAX_NAME_CANDIDATES
    )
    if canonical_base is None:
        if candidates:
            # 候補がある場合はエラーにせず、ポケモン名欄直下の候補ボタンから選択させる
            st.session_state.form_add_error = None
            st.session_state.form_add_notice = (
                "ポケモン名欄の下に表示された候補から正式名称を選択してください。"
            )
        else:
            st.session_state.form_add_notice = None
            st.session_state.form_add_error = f"「{raw_name}」はpokedex_numbers.txtに存在しません。"
        return

    # 入力欄もマスタ正式表記へ揃える（先頭 S を入力していた場合は維持）
    normalized_input = f"S{canonical_base}" if has_s_prefix else canonical_base
    st.session_state.form_name = normalized_input
    st.session_state.form_name_widget = normalized_input
    st.session_state.form_cand_dismissed_for = normalized_input

    # シャドウ判定：チェックボックスまたはポケモン名先頭 S
    cb_shadow = st.session_state.form_shadow
    shadow_flag = cb_shadow or has_s_prefix
    display_name = f"S{canonical_base}" if shadow_flag else canonical_base

    st.session_state.form_requests.append(
        (display_name, league, int(iv_a), int(iv_d), int(iv_h), shadow_flag)
    )
    st.session_state.form_add_error = None
    st.session_state.form_add_notice = None
    # リスト構成が変わるため、おすすめタグの不整合を防ぐ目的で計算結果を未計算へ戻す（Rev1.7）
    _clear_form_calc_results()
    # 追加成功後は IV 3項目と入力対象カーソル（攻撃IV）のみを初期状態へ戻し、
    # ポケモン名・リーグ・シャドウは連続入力のためそのまま維持する（仕様書 2-1 章 Rev1.6）
    _reset_iv_inputs()


def _delete_form_entry(index: int) -> None:
    """追加済みリストの指定行を削除し、計算結果を未計算状態へ戻す。"""
    if 0 <= index < len(st.session_state.form_requests):
        st.session_state.form_requests.pop(index)
        _clear_form_calc_results()


def _clear_form_list() -> None:
    """追加済みリスト・フォーム入力・一括置換入力・計算結果をすべて初期化する。"""
    # on_click コールバックは次ターンのウィジェット描画より前に実行されるため、
    # ウィジェットの key に対応する session_state を例外なく安全にリセットできる
    st.session_state.form_requests = []
    st.session_state.form_name = ""
    st.session_state.form_league = "S"
    st.session_state.form_shadow = False
    st.session_state.form_name_widget = ""
    st.session_state.form_league_widget = "S"
    st.session_state.form_shadow_widget = False
    st.session_state.form_add_error = None
    st.session_state.form_add_notice = None
    st.session_state.form_cand_dismissed_for = None
    st.session_state.replace_to_cand_dismissed_for = None
    # 一括置換パネルの入力値と展開状態（折りたたみ）を初期化（仕様書 4 章 Rev1.9・Rev1.10）
    st.session_state.replace_name_from = ""
    st.session_state.replace_league_from = "変更なし"
    st.session_state.replace_name_to = ""
    st.session_state.replace_league_to = "変更なし"
    st.session_state.replace_expander_rev += 1
    _clear_form_calc_results()
    _reset_iv_inputs()


def _select_iv_target(target_index: int) -> None:
    """IV の入力対象カーソル（0: 攻撃IV, 1: 防御IV, 2: HP IV）を切り替える。"""
    st.session_state.form_iv_target = target_index


def _press_iv_digit(digit: int) -> None:
    """共有キーパッドの数字ボタン押下時：現在の入力対象へ値を設定し、次項目へ進める。"""
    target_idx: int = st.session_state.form_iv_target
    field_key, _ = _IV_FIELDS[target_idx]
    st.session_state[field_key] = digit
    # 攻撃(0) → 防御(1) → HP(2) へ自動移動（HP 入力後は HP のまま留まる）
    if target_idx < len(_IV_FIELDS) - 1:
        st.session_state.form_iv_target = target_idx + 1


def _build_added_table_html(
    form_requests: list[tuple],
    calc_rows: list[dict[str, Any]] | None,
    calc_tag_map: dict[int, set[str]] | None,
) -> str:
    """追加済みリスト右側エリア用の1行等幅テーブル HTML（横スクロール対応）を生成する。"""
    has_calc = calc_rows is not None and len(calc_rows) == len(form_requests)
    tag_map = calc_tag_map or {}

    header_html = ""
    if has_calc:
        header_html = (
            "<thead><tr>"
            '<th class="scp-col-left">個体</th>'
            '<th class="scp-col-num">SCPRANK</th>'
            '<th class="scp-col-num">SCP</th>'
            '<th class="scp-col-num">ATK</th>'
            '<th class="scp-col-num">CP</th>'
            '<th class="scp-col-num">Level</th>'
            '<th class="scp-col-left scp-col-tags"></th>'
            "</tr></thead>"
        )

    body_rows: list[str] = []
    for i, (n, lg, a, d, h, _sw) in enumerate(form_requests):
        id_text = html.escape(f"{n}/{lg}/{a}/{d}/{h}")
        if not has_calc or calc_rows is None:
            body_rows.append(f'<tr><td class="scp-col-left">{id_text}</td></tr>')
            continue

        row = calc_rows[i]
        row_tags = tag_map.get(row["idx"], set())
        tag_spans: list[str] = []
        if row["level"] > 50.0:
            tag_spans.append('<span class="scp-tag scp-tag-rb">[RB]</span>')
        for tag in _TAG_ORDER:
            if tag in row_tags:
                tag_spans.append(f'<span class="scp-tag">{html.escape(tag)}</span>')

        body_rows.append(
            "<tr>"
            f'<td class="scp-col-left">{id_text}</td>'
            f'<td class="scp-col-num scp-col-rank">{row["rank"]:04d}</td>'
            f'<td class="scp-col-num">{row["scp"]}</td>'
            f'<td class="scp-col-num">{row["atk"]:.2f}</td>'
            f'<td class="scp-col-num">{row["cp"]}</td>'
            f'<td class="scp-col-num">{row["level"]:.1f}</td>'
            f'<td class="scp-col-left scp-col-tags">{"".join(tag_spans)}</td>'
            "</tr>"
        )

    return (
        '<div class="scp-scroll-wrap">'
        '<table class="scp-table">'
        f"{header_html}"
        f"<tbody>{''.join(body_rows)}</tbody>"
        "</table>"
        "</div>"
    )


def _run_calculation(
    target_requests: list[tuple],
) -> tuple[list[dict[str, Any]], dict[int, set[str]], str]:
    """SCP ランク計算・おすすめタグ判定・出力テキスト生成を実行し、進捗を表示する。"""
    status_box = st.empty()
    progress_box = st.empty()
    status_box.info(f"{len(target_requests)}件を計算します。しばらくお待ちください...")
    progress_bar = progress_box.progress(0)

    try:
        calc_rows = calculate_results(
            target_requests,
            _pokedex,
            on_progress=lambda curr, total: progress_bar.progress(curr / total),
        )
    except ValueError as e:
        status_box.empty()
        progress_box.empty()
        st.error(str(e))
        st.stop()

    calc_tag_map = assign_recommend_tags(calc_rows, _pokedex)
    calc_output = format_output(calc_rows, calc_tag_map)
    status_box.success("計算完了！")
    progress_box.empty()
    return calc_rows, calc_tag_map, calc_output


def _render_detail_output(output_text: str) -> None:
    """下部の詳細結果テーブル（st.code）と output.txt ダウンロードボタンを表示する。"""
    st.subheader("結果")
    st.code(output_text, language="text")
    st.download_button(
        label="📥 output.txt をダウンロード",
        data=output_text.encode("utf-8"),
        file_name="output.txt",
        mime="text/plain",
    )


# ============================================================
# 入力方法の選択
# ============================================================
input_mode = st.radio(
    "入力方法を選択",
    ["フォームで入力", "ファイルをアップロード"],
    horizontal=True,
)

# ============================================================
# フォーム入力モード
# ============================================================
if input_mode == "フォームで入力":
    # スコープ限定 CSS を適用（横並び維持・ボタン幅調整・操作ボタン色分け）
    st.html(_FORM_UI_CSS)

    # ウィジェット key が未初期化（初回描画やモード切替直後）の場合は永続キーから復元する
    if "form_name_widget" not in st.session_state:
        st.session_state.form_name_widget = st.session_state.form_name
    if "form_league_widget" not in st.session_state:
        st.session_state.form_league_widget = st.session_state.form_league
    if "form_shadow_widget" not in st.session_state:
        st.session_state.form_shadow_widget = st.session_state.form_shadow

    # ポケモン名・リーグ一括置換パネル
    # Rev1.1 変更点：「入力方法を選択」の直後・ポケモン名入力欄の直前に配置
    # 表示条件：リストの件数に関わらず常に表示（旧実装では 1 件以上のときのみ）
    with st.expander(
        "ポケモン名・リーグを一括置換",
        expanded=False,
        key=f"bulk_replace_expander_{st.session_state.replace_expander_rev}",
    ):
        _LEAGUE_OPTIONS = ["変更なし", "S", "H", "M"]
        col1, col2 = st.columns(2)
        with col1:
            st.caption("置換前")
            replace_name_from = st.text_input(
                "ポケモン名（空欄=全対象）",
                placeholder="例：リザードン",
                key="replace_name_from",
            )
            replace_league_from = st.selectbox("リーグ", _LEAGUE_OPTIONS, key="replace_league_from")
        with col2:
            st.caption("置換後")
            replace_name_to = st.text_input(
                "ポケモン名（空欄=変更なし）",
                placeholder="例：リザードン",
                key="replace_name_to",
                on_change=_normalize_replace_name_to,
            )
            replace_league_to = st.selectbox("リーグ", _LEAGUE_OPTIONS, key="replace_league_to")

        # 置換後のポケモン名に候補がある場合（未一致、または完全一致＋派生あり）は候補ボタンを表示
        raw_replace_to = replace_name_to.strip()
        replace_to_canonical, replace_to_has_s, replace_to_candidates = (
            resolve_pokemon_name(raw_replace_to, _pokedex, _MAX_NAME_CANDIDATES)
            if raw_replace_to
            else (None, False, [])
        )
        if (
            raw_replace_to
            and replace_to_candidates
            and raw_replace_to != st.session_state.replace_to_cand_dismissed_for
        ):
            _render_candidate_buttons(
                replace_to_candidates,
                has_s_prefix=replace_to_has_s,
                container_key="replace_to_candidates",
                key_prefix="rep_to_cand",
                caption="置換後の候補から選択（1タップで入力）：",
                on_select=_select_replace_to_candidate,
            )

        if st.button("置換実行"):
            name_from = replace_name_from.strip()
            name_to = raw_replace_to
            if name_to and replace_to_canonical is None and replace_to_candidates:
                st.info("置換後のポケモン名を上の候補から選択してください。")
            else:
                new_list, success_msg, err_msg = apply_bulk_replace(
                    st.session_state.form_requests,
                    name_from,
                    replace_league_from,
                    name_to,
                    replace_league_to,
                    _pokedex,
                )
                if err_msg:
                    if err_msg == "条件に一致する行がリストに存在しません。":
                        st.warning(err_msg)
                    else:
                        st.error(err_msg)
                else:
                    st.session_state.form_requests = new_list
                    _clear_form_calc_results()
                    st.success(success_msg)
                    st.rerun()

    # ポケモン名・リーグ（フォーム外に置き、追加後も値を保持）
    # Rev1.3 変更点：1行目に「ポケモン名」「リーグ」を2列横並び（スマホ縦画面でも折り返さない）
    with st.container(key="pokemon_league_row"):
        col1, col2 = st.columns([3, 1])
        with col1:
            st.text_input(
                "ポケモン名",
                placeholder="例：カメックス",
                key="form_name_widget",
                on_change=_on_change_form_name,
            )
        with col2:
            st.selectbox(
                "リーグ",
                _LEAGUE_CHOICES,
                key="form_league_widget",
                on_change=_sync_form_inputs,
            )

    # ポケモン名入力欄の直下に候補ボタンを表示（未一致、または完全一致＋派生あり：Rev1.11・Rev1.12）
    raw_form_name = st.session_state.form_name_widget.strip()
    form_canonical, form_has_s, form_candidates = (
        resolve_pokemon_name(raw_form_name, _pokedex, _MAX_NAME_CANDIDATES)
        if raw_form_name
        else (None, False, [])
    )
    if (
        raw_form_name
        and form_candidates
        and raw_form_name != st.session_state.form_cand_dismissed_for
    ):
        _render_candidate_buttons(
            form_candidates,
            has_s_prefix=form_has_s,
            container_key="form_name_candidates",
            key_prefix="form_cand",
            caption="候補から選択（1タップで入力）：",
            on_select=_select_form_candidate,
        )

    # シャドウ（2行目：スマホ縦画面での入力幅確保のため下段に独立配置）
    st.checkbox(
        "シャドウ",
        key="form_shadow_widget",
        on_change=_sync_form_inputs,
    )

    # IV 現在の入力値表示（1行・3列横並び、スマホ縦画面でも折り返さない）
    # Rev1.4 変更点：スクロール不要の電卓風共有キーパッド方式へ変更。
    # フォーカス中の枠を primary で強調表示し、任意の枠をタップすると入力対象を切り替えられる。
    with st.container(key="iv_inputs_row"):
        iv_cols = st.columns(len(_IV_FIELDS))
        for idx, (field_key, label) in enumerate(_IV_FIELDS):
            current_val = st.session_state[field_key]
            val_text = "-" if current_val is None else str(current_val)
            is_focused = st.session_state.form_iv_target == idx
            # Markdown の「半角スペース2つ + 改行」でラベルと現在値を 2 行表示にする
            btn_label = f"{label}  \n**{val_text}**"
            with iv_cols[idx]:
                st.button(
                    btn_label,
                    key=f"iv_slot_{idx}",
                    type="primary" if is_focused else "secondary",
                    width="stretch",
                    on_click=_select_iv_target,
                    args=(idx,),
                )

    # 共有キーパッド（0〜15 の 4列×4行グリッド、スマホ縦画面でも4列横並びを維持）
    with st.container(key="iv_keypad_grid"):
        for row_digits in _IV_KEYPAD_ROWS:
            pad_cols = st.columns(len(row_digits))
            for col, digit in zip(pad_cols, row_digits):
                with col:
                    st.button(
                        str(digit),
                        key=f"iv_pad_{digit}",
                        width="stretch",
                        on_click=_press_iv_digit,
                        args=(digit,),
                    )

    # 追加ボタン（共有キーパッドの直下に画面横幅いっぱい・緑系で配置：仕様書 2-1 章 Rev1.5・Rev1.6）
    with st.container(key="add_btn_container"):
        st.button(
            "追加",
            key="add_iv_btn",
            width="stretch",
            on_click=_add_form_entry,
        )

    # 追加時のバリデーションエラー・候補選択案内があれば表示して1回で消費する
    add_error = st.session_state.form_add_error
    st.session_state.form_add_error = None
    if add_error:
        st.error(add_error)
    add_notice = st.session_state.form_add_notice
    st.session_state.form_add_notice = None
    if add_notice:
        st.info(add_notice)

    # 計算実行ボタン（「追加」の直下に横幅いっぱい・青系で常時表示：仕様書 2-1・4 章 Rev1.6）
    # Rev1.7：追加済みリスト描画前に計算・session_state 保存まで済ませ、同一ターンで右側へ反映する
    with st.container(key="calc_btn_container"):
        calc_clicked = st.button("✅ 計算実行", key="calc_run_btn", width="stretch")

    if calc_clicked:
        if not st.session_state.form_requests:
            # Rev1.1 変更点：0 件のまま計算実行した場合は警告を表示する
            st.warning("有効な行がありません。")
        else:
            calc_rows, calc_tag_map, calc_output = _run_calculation(
                list(st.session_state.form_requests)
            )
            st.session_state.form_calc_rows = calc_rows
            st.session_state.form_calc_tag_map = calc_tag_map
            st.session_state.form_calc_output = calc_output

    # 追加済みリスト（1 件以上のときのみ見出しと一覧を表示）
    # Rev1.8：左列に削除ボタン（✕）を縦固定配置、右列に横スクロール等幅テーブルを配置
    if st.session_state.form_requests:
        st.subheader(f"追加済みリスト（{len(st.session_state.form_requests)}件）")
        saved_rows = st.session_state.form_calc_rows
        saved_tag_map = st.session_state.form_calc_tag_map or {}
        has_calc = saved_rows is not None and len(saved_rows) == len(st.session_state.form_requests)

        with st.container(key="added_list_area"):
            col_del, col_table = st.columns([1, 9])
            with col_del:
                if has_calc:
                    st.html('<div class="scp-del-header-spacer"></div>')
                for i in range(len(st.session_state.form_requests)):
                    st.button(
                        "✕",
                        key=f"del_{i}",
                        on_click=_delete_form_entry,
                        args=(i,),
                    )
            with col_table:
                st.html(
                    _build_added_table_html(
                        st.session_state.form_requests,
                        saved_rows if has_calc else None,
                        saved_tag_map if has_calc else None,
                    )
                )

    # リストをクリアボタン（追加済みリスト付近に常時表示：仕様書 4 章 Rev1.6）
    # 全幅未満の適度な横長幅・赤系で配置する
    with st.container(key="clear_btn_container"):
        col_clear, _ = st.columns([3, 2])
        with col_clear:
            # Rev1.3・Rev1.4・Rev1.6 変更点：on_click コールバックでリストと
            # 入力状態（名前・リーグ・シャドウ・IV・カーソル）を一括初期化
            st.button(
                "🗑️ リストをクリア",
                key="clear_list_btn",
                width="stretch",
                on_click=_clear_form_list,
            )

    # 下部詳細テーブル・ダウンロードエリア（計算済み時のみ従来どおり表示）
    if st.session_state.form_calc_output:
        _render_detail_output(st.session_state.form_calc_output)

# ============================================================
# ファイルアップロードモード
# ============================================================
else:
    uploaded = st.file_uploader("rank_cheker_input.txt をアップロード", type=["txt"])
    with st.expander("rank_cheker_input.txt のフォーマット"):
        st.code(
            "# ポケモン名/リーグ(S/H/M)/攻撃IV/防御IV/HPIV\n"
            "# リーグ: S=スーパー(1500) H=ハイパー(2500) M=マスター\n"
            "# IV範囲: 0〜15\n"
            "# シャドウはポケモン名の先頭にSをつける\n"
            "プクリン/S/1/12/6\n"
            "プクリン/S/2/14/6\n"
            "Sプクリン/S/1/13/6\n"
            "ラッキー/H/15/15/15",
            language="text",
        )
    st.download_button(
        label="📥 テンプレートをダウンロード（rank_cheker_input_templete.txt）",
        data=_template_bytes,
        file_name="rank_cheker_input_templete.txt",
        mime="text/plain",
    )

    if uploaded is not None:
        text = uploaded.read().decode("utf-8")
        parsed, errors = parse_rank_input(text, _pokedex)
        if errors:
            st.error("入力エラーがあります：")
            for e in errors:
                st.write(f"- {e}")
            st.stop()
        if not parsed:
            st.warning("有効な行がありません。")
            st.stop()
        _, _, upload_output = _run_calculation(parsed)
        _render_detail_output(upload_output)
