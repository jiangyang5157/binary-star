#!/usr/bin/env bash
# 干净卸载 Orca.app（macOS）。默认 dry-run，只打印计划；加 --apply 才会真正删除。
#
#   ./uninstall-orca.sh                       # 预演
#   ./uninstall-orca.sh --apply               # 全部删除（含会话/工作区数据）
#   ./uninstall-orca.sh --apply --keep-data   # 只删应用与 CLI，保留 ~/Library/Application Support/orca 等数据
#
# 必须在 Orca 之外的终端（Terminal.app / iTerm）里运行：Orca 内的进程会随 Orca 退出而中断。
# 确需在 Orca 内运行时（会中断当前会话），显式设置 ORCA_UNINSTALL_FORCE=1。
set -euo pipefail

APPLY=0
KEEP_DATA=0
for a in "$@"; do
  case "$a" in
    --apply) APPLY=1 ;;
    --keep-data) KEEP_DATA=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "未知参数: $a" >&2; exit 2 ;;
  esac
done

run() { if [ "$APPLY" = 1 ]; then "$@"; else printf '  [dry-run] %s\n' "$*"; fi; }
say() { printf '%s\n' "$*"; }

# --- 安全护栏：不要在 Orca 内部运行（否则会杀掉当前会话） -------------------
inside_orca=0
# Orca 的终端会注入这些变量（其 agent hook 依赖它们）
[ -n "${ORCA_PANE_KEY-}${ORCA_AGENT_PANE-}${ORCA_AGENT_HOOK_PORT-}" ] && inside_orca=1
pid=$PPID
while [ -n "$pid" ] && [ "$pid" -gt 1 ] 2>/dev/null; do
  cmd=$(ps -o command= -p "$pid" 2>/dev/null || true)
  case "$cmd" in
    *"/Orca.app/"*|*orca-provider-exec*) inside_orca=1; break ;;
  esac
  pid=$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ' || true)
done
if [ "$inside_orca" = 1 ] && [ "${ORCA_UNINSTALL_FORCE-}" != "1" ]; then
  echo "✗ 检测到你正在 Orca 内部运行，退出 Orca 会中断本脚本和当前会话。" >&2
  echo "  请打开 Terminal.app 或 iTerm 再运行；确需继续请设 ORCA_UNINSTALL_FORCE=1。" >&2
  exit 1
fi

say "== 1. 退出 Orca 与后台守护进程 =="
if pgrep -f "/Applications/Orca.app/Contents/MacOS/" >/dev/null 2>&1; then
  run osascript -e 'quit app "Orca"'
  if [ "$APPLY" = 1 ]; then
    for _ in $(seq 1 15); do
      pgrep -f "/Applications/Orca.app/Contents/MacOS/" >/dev/null 2>&1 || break
      sleep 1
    done
    pgrep -f "/Applications/Orca.app/Contents/MacOS/" >/dev/null 2>&1 && {
      say "  仍残留，强制结束"; pkill -f "/Applications/Orca.app/Contents/MacOS/" || true; sleep 1; }
  fi
else
  say "  Orca 未在运行"
fi
run pkill -f "Application Support/orca/daemon" || true
run pkill -f "Orca Agents.app/Contents/MacOS" || true

say "== 2. 移除 CLI 软链 =="
if [ -L /usr/local/bin/orca ]; then
  case "$(readlink /usr/local/bin/orca)" in
    */Applications/Orca.app/*) run rm -f /usr/local/bin/orca ;;
    *) say "  /usr/local/bin/orca 指向别处，跳过：$(readlink /usr/local/bin/orca)" ;;
  esac
else
  say "  /usr/local/bin/orca 不存在"
fi

say "== 3. 删除应用本体 =="
if [ -d /Applications/Orca.app ]; then
  say "  /Applications/Orca.app ($(du -sh /Applications/Orca.app | cut -f1))"
  run rm -rf /Applications/Orca.app
else
  say "  /Applications/Orca.app 不存在"
fi

if [ "$KEEP_DATA" = 1 ]; then
  say "== 4. 保留用户数据（--keep-data） =="
else
  say "== 4. 删除用户数据 =="
  for p in \
    "$HOME/Library/Application Support/orca" \
    "$HOME/Library/Caches/com.stablyai.orca" \
    "$HOME/Library/Preferences/com.stablyai.orca.plist" \
    "$HOME/Library/Saved Application State/com.stablyai.orca.savedState" \
    "$HOME/Library/HTTPStorages/com.stablyai.orca" \
    "$HOME/Library/HTTPStorages/com.stablyai.orca.binarycookies" \
    "$HOME/.orca"; do
    [ -e "$p" ] || continue
    say "  $p ($(du -sh "$p" 2>/dev/null | cut -f1))"
    run rm -rf "$p"
  done

  # ~/Orca 只放空的工作区占位目录；一旦里面有文件就跳过，避免误删 worktree
  if [ -d "$HOME/Orca" ]; then
    if [ -n "$(find "$HOME/Orca" -type f -print -quit 2>/dev/null)" ]; then
      say "  ⚠ ~/Orca 内有文件，已跳过，请手动确认："
      find "$HOME/Orca" -maxdepth 2 -mindepth 1 | sed 's/^/      /'
    else
      say "  $HOME/Orca (空工作区目录)"
      run rm -rf "$HOME/Orca"
    fi
  fi
fi

say "== 5. 清理其它 Agent 里的 Orca 集成 =="
for s in orca-cli orchestration; do
  [ -L "$HOME/.claude/skills/$s" ] && { say "  ~/.claude/skills/$s"; run rm -f "$HOME/.claude/skills/$s"; }
done
for d in "$HOME/.agents/skills/orca-cli" "$HOME/.agents/skills/orchestration"; do
  [ -d "$d" ] && { say "  $d"; run rm -rf "$d"; }
done

python3 - "$APPLY" <<'PY'
import json, os, sys
apply_ = sys.argv[1] == "1"
home = os.path.expanduser("~")

def rewrite(path, mutate, label):
    if not os.path.exists(path):
        return
    raw = open(path, encoding="utf-8").read()
    try:
        data = json.loads(raw)
    except Exception as e:
        print(f"  ! {label} 解析失败，跳过：{e}")
        return
    mode = os.stat(path).st_mode
    changed, data = mutate(data)
    print(f"  {label}: {'将清理' if changed else '无 Orca 残留'}"
          + ("" if not changed else ("" if apply_ else "（dry-run 未写入）")))
    if changed and apply_:
        with open(path + ".orca-uninstall.bak", "w", encoding="utf-8") as f:
            f.write(raw)
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        os.chmod(path, mode)

def strip_hooks(d):
    n = 0
    hooks = d.get("hooks", {})
    for ev in list(hooks):
        keep = []
        for entry in hooks[ev]:
            cmds = " ".join(h.get("command", "") for h in entry.get("hooks", []))
            if ".orca/agent-hooks" in cmds or "orca-agent-view" in cmds:
                n += 1
            else:
                keep.append(entry)
        if keep:
            hooks[ev] = keep
        else:
            del hooks[ev]
    if not hooks:
        d.pop("hooks", None)
    return n > 0, d

def strip_keys(d):
    b = d.get("bindings", [])
    n = 0
    for ctx in b:
        for k, v in list(ctx.get("bindings", {}).items()):
            if "orca-agent-view" in str(v):
                del ctx["bindings"][k]
                n += 1
    b[:] = [c for c in b if c.get("bindings")]
    return n > 0, d

def drop_file_if_only(d):
    ok = set(d) <= {"orca-status"}
    return ok, d

rewrite(os.path.join(home, ".claude/settings.json"), strip_hooks, "~/.claude/settings.json hooks")
rewrite(os.path.join(home, ".claude/keybindings.json"), strip_keys, "~/.claude/keybindings.json")
PY

for f in "$HOME/.claude/orca-agent-view.json" "$HOME/.claude/orca-agent-view.json.bak"; do
  [ -e "$f" ] && { say "  $f"; run rm -f "$f"; }
done

# 这两个文件整体都是 Orca 写的
if [ -f "$HOME/.gemini/config/hooks.json" ] && grep -qi "orca" "$HOME/.gemini/config/hooks.json"; then
  say "  ~/.gemini/config/hooks.json（整个文件由 Orca 生成）"
  run rm -f "$HOME/.gemini/config/hooks.json"
fi
if [ -f "$HOME/.gemini/antigravity-cli/settings.json" ] && grep -qi "orca" "$HOME/.gemini/antigravity-cli/settings.json"; then
  say "  ~/.gemini/antigravity-cli/settings.json（整个文件由 Orca 生成）"
  run rm -f "$HOME/.gemini/antigravity-cli/settings.json"
fi

say "== 6. 清理 Keychain 与隐私授权 =="
say "  Keychain: orca Safe Storage"
run bash -c 'security delete-generic-password -s "orca Safe Storage" >/dev/null 2>&1'
say "  TCC: com.stablyai.orca"
run tccutil reset All com.stablyai.orca

say "== 7. 验证$([ "$APPLY" = 1 ] || echo "（dry-run 下显示的是当前状态）") =="
chk() { if eval "$2"; then say "  ✗ $1 仍存在"; else say "  ✓ $1 已清除"; fi; }
chk "应用本体" "[ -d /Applications/Orca.app ]"
chk "CLI 软链" "[ -e /usr/local/bin/orca ]"
chk "应用数据" "[ -d \"$HOME/Library/Application Support/orca\" ]"
chk "缓存" "[ -d \"$HOME/Library/Caches/com.stablyai.orca\" ]"
chk "~/.orca" "[ -d \"$HOME/.orca\" ]"
chk "Claude hooks" "grep -q '.orca/agent-hooks' \"$HOME/.claude/settings.json\" 2>/dev/null"
chk "Gemini hooks" "grep -qi orca \"$HOME/.gemini/config/hooks.json\" 2>/dev/null"
chk "Keychain" "security find-generic-password -s 'orca Safe Storage' >/dev/null 2>&1"

say ""
say "剩余需手动确认：系统设置 → 通用 → 登录项与扩展，删除名为 Orca 的条目（若存在）。"
say "完成。$([ "$APPLY" = 1 ] || echo '以上为 dry-run；确认无误后加 --apply 执行。')"
