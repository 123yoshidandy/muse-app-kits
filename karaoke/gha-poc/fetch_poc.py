"""GHA PoC: JOYSOUNDうたスキ / DAM★とも へのログインと一覧取得の可否確認。

判定基準:
  1. GHA実行環境からログインできるか
  2. 一覧ページが表示され件数が数えられるか
  3. CAPTCHA・403等のブロック兆候がないか

個人情報（パスワード、ニックネーム等）はログに出力しない。
結果は result.json にサイトごとの判定と、フォーム構造の要約（name/typeのみ）を書き出す。

事前調査（2026-12-08、読み取り専用）で確認済みの前提:
  - JOYSOUND: ログインは https://utasuki.joysound.com/utasuki/login/ のSPA。
    ID欄プレースホルダ「ID」、パスワード欄プレースホルダ「パスワード」、
    「ログイン有効時間を延長する」チェックボックス（初期チェックあり）、
    ログインボタン。CAPTCHA表示なし。ログイン成功後は /utasuki/ 配下へ遷移。
    URLは末尾スラッシュ付きを使う（なしだと証明書警告になる場合がある）。
  - DAM: ログイン済み状態では Login.do のURLのままマイページ内容が表示される。
    会員コンソールはJavaScriptモーダル方式のため、ログインもモーダル経由の
    可能性がある（未確認）。成功判定は MyPage.do の内容で行う。
"""

import json
import os
import re
import sys

from playwright.sync_api import sync_playwright

TARGET = os.environ.get("TARGET", "both")

SITES = {
    "joysound": {
        "login_url": "https://utasuki.joysound.com/utasuki/login/",
        "list_url": "https://utasuki.joysound.com/utasuki/mypage/analysis/?tabName=history",
        "id_env": "JOYSOUND_ID",
        "pw_env": "JOYSOUND_PASSWORD",
        # 結果りれきの点数表示（例: 92.632点）を件数の目安にする
        "count_pattern": r"\d{2,3}\.\d{3}点",
        "login_ok_markers": ["ログアウト", "マイルーム", "マイ採点"],
    },
    "dam": {
        "login_url": "https://www.clubdam.com/app/damtomo/auth/member/Login.do",
        "list_url": "https://www.clubdam.com/app/damtomo/mydenmoku/myhistoryListUp.do",
        "mypage_url": "https://www.clubdam.com/app/damtomo/MyPage.do",
        "id_env": "DAM_ID",
        "pw_env": "DAM_PASSWORD",
        # MYりれきのキー表示（♯n / ♭n）行を件数の目安にする
        "count_pattern": r"[♯♭]\d",
        "login_ok_markers": ["ログアウト", "マイページ", "MYりれき"],
    },
}

BLOCK_MARKERS = ["captcha", "CAPTCHA", "認証コード", "アクセスが制限", "403 Forbidden"]

FORM_DUMP_JS = """() => ({
  forms: [...document.querySelectorAll('form')].map(f => ({action: f.action, method: f.method})),
  inputs: [...document.querySelectorAll('input, button')].map(i => ({
    tag: i.tagName, type: i.type || '', name: i.name || '', id: i.id || '',
    placeholder: i.placeholder || '',
    hiddenValue: i.type === 'hidden' ? (i.value ? '値あり' : '値なし') : undefined
  }))
})"""


def find_id_input(page, name):
    if name == "joysound":
        loc = page.get_by_placeholder("ID")
        if loc.count() > 0:
            return loc.first
    return page.locator(
        "input[type='text']:visible, input[type='email']:visible, input:not([type]):visible"
    ).first


def find_pw_input(page, name):
    if name == "joysound":
        loc = page.get_by_placeholder("パスワード")
        if loc.count() > 0:
            return loc.first
    return page.locator("input[type='password']:visible").first


def find_submit(page, name):
    if name == "joysound":
        loc = page.get_by_role("button", name="ログイン")
        if loc.count() > 0:
            return loc.first
    return page.locator(
        "button[type='submit'], input[type='submit'], button:has-text('ログイン')"
    ).first


def check_site(browser, name, cfg):
    result = {
        "site": name,
        "login_ok": False,
        "list_count": None,
        "blocked": False,
        "form_structure": None,
        "error": None,
    }
    user_id = os.environ.get(cfg["id_env"], "")
    password = os.environ.get(cfg["pw_env"], "")
    if not user_id or not password:
        result["error"] = f"secrets missing: {cfg['id_env']} / {cfg['pw_env']}"
        return result

    page = browser.new_page()
    try:
        resp = page.goto(cfg["login_url"], wait_until="domcontentloaded", timeout=30000)
        if resp and resp.status >= 400:
            result["blocked"] = resp.status in (403, 429)
            result["error"] = f"login page HTTP {resp.status}"
            return result
        page.wait_for_timeout(2000)

        body = page.inner_text("body")
        if any(m in body for m in BLOCK_MARKERS):
            result["blocked"] = True
            result["error"] = "block marker on login page"
            return result

        # DAMは会員コンソール（モーダル）経由の可能性があるため、
        # パスワード欄が見えない場合は「ログイン」リンク/ボタンを開く
        pw_input = find_pw_input(page, name)
        if pw_input.count() == 0 or not pw_input.is_visible():
            opener = page.locator(
                "a:has-text('ログイン'), button:has-text('ログイン')"
            ).first
            if opener.count() > 0:
                opener.click()
                page.wait_for_timeout(2000)
                pw_input = find_pw_input(page, name)

        result["form_structure"] = page.evaluate(FORM_DUMP_JS)

        pw_input.wait_for(timeout=15000)
        id_input = find_id_input(page, name)
        id_input.fill(user_id)
        pw_input.fill(password)

        find_submit(page, name).click()
        page.wait_for_load_state("domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)

        body = page.inner_text("body")
        if any(m in body for m in BLOCK_MARKERS):
            result["blocked"] = True
            result["error"] = "block marker after login submit"
            page.screenshot(path=f"failure-{name}.png")
            return result

        if name == "joysound":
            result["login_ok"] = (
                "/utasuki/" in page.url and "/login" not in page.url
            ) or any(m in body for m in cfg["login_ok_markers"])
        else:
            # DAMはLogin.doのURLのままマイページ内容が出るため内容で判定し、
            # MyPage.do への到達も確認する
            result["login_ok"] = any(m in body for m in cfg["login_ok_markers"])
            if result["login_ok"]:
                page.goto(cfg["mypage_url"], wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(2000)
                body = page.inner_text("body")
                result["login_ok"] = any(m in body for m in cfg["login_ok_markers"])

        if not result["login_ok"]:
            result["error"] = "login success markers not found"
            page.screenshot(path=f"failure-{name}.png")
            return result

        resp = page.goto(cfg["list_url"], wait_until="domcontentloaded", timeout=30000)
        if resp and resp.status >= 400:
            result["blocked"] = resp.status in (403, 429)
            result["error"] = f"list page HTTP {resp.status}"
            return result
        page.wait_for_timeout(3000)
        # スクロールで追加読み込みされる一覧に対応
        for _ in range(5):
            page.mouse.wheel(0, 4000)
            page.wait_for_timeout(1000)

        body = page.inner_text("body")
        result["list_count"] = len(re.findall(cfg["count_pattern"], body))
        return result
    except Exception as e:  # noqa: BLE001 - PoCのため概要だけ記録する
        result["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        try:
            page.screenshot(path=f"failure-{name}.png")
        except Exception:
            pass
        return result
    finally:
        page.close()


def main():
    targets = ["joysound", "dam"] if TARGET == "both" else [TARGET]
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        for name in targets:
            r = check_site(browser, name, SITES[name])
            results.append(r)
            print(json.dumps(r, ensure_ascii=False))
        browser.close()

    with open("result.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    ok = all(r["login_ok"] and r["list_count"] for r in results)
    print("POC_RESULT:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
