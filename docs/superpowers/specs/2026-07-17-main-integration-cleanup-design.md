# 主分支集成与安全去冗余设计

## 目标

将 `codex/warm-paper-ui` 的完整页面改造安全整合到 `main`，删除经过引用审计确认的冗余文件，保护本地运行数据库，并将验证后的 `main` 推送到 `https://github.com/qing188she/structguard.git`。

## 清理范围

- 删除未被模板引用、仅保留兼容注释的 `structguard_web/static/css/refinements.css`。
- 删除不包含实际图片资源、仅作占位说明的 `structguard_web/static/img/README.md`；目录为空时不在 Git 中保留。
- 在根 `.gitignore` 中加入 `.superpowers/` 和 `.workbuddy/`，避免本地设计工具状态和个人工作记录进入仓库。
- 增加前端仓库卫生契约，确认模板只加载 `style.css`、旧样式文件和图片占位文件均不存在。

## 明确保留

- 保留全部 Python、JavaScript、模板、测试、用户文档和设计/实施记录。
- 保留 Git 已跟踪的 `structguard_web/structguard.db` 基线，不提交当前工作目录中的运行时数据库变化。
- 保留 `.idea`、`.venv`、pytest 缓存、备份目录和工作树等现有忽略规则，不删除用户本地目录。

## 数据保护

- 合并前记录 `main` 当前提交编号，作为代码回滚点。
- 使用 SQLite 在线备份 API 将当前主工作区数据库备份到 `structguard_web/backups/`；该目录已被 Git 忽略。
- 功能分支工作树含有未提交数据库变化，因此合并和推送后仍保留该工作树与分支，不执行删除。

## 集成流程

1. 在 `codex/warm-paper-ui` 上以测试先行方式完成冗余清理并提交。
2. 在功能分支运行完整测试、引用扫描和 Git 状态检查。
3. 获取远程 `origin` 最新状态，确认远程 `main` 未出现无法快进整合的新提交。
4. 在主工作区将 `codex/warm-paper-ui` 合并到 `main`，不暂存或覆盖本地数据库变化。
5. 在合并后的 `main` 再运行完整测试、冗余扫描和数据库完整性检查。
6. 将本地 `main` 推送到 `origin/main`，再读取远程引用确认两端提交编号一致。

## 异常处理

- 若清理测试失败，先修复再合并。
- 若远程 `main` 已前进，停止推送并先评估远程变更，不强制推送。
- 若本地数据库阻止合并或完整性检查失败，停止操作并使用备份恢复，不丢弃用户数据。
- 若合并后测试失败，不推送 GitHub；保留分支和回滚点供修复。

## 验收标准

1. `main` 包含暖纸 UI、调试窗口统一配色和放大的侧栏品牌区。
2. `refinements.css` 与 `static/img/README.md` 不再存在，且没有引用残留。
3. `.superpowers/` 与 `.workbuddy/` 被 Git 忽略。
4. 当前数据库变化未进入提交，在线备份通过 SQLite 完整性检查。
5. 合并前后完整测试均通过。
6. GitHub `origin/main` 与本地 `main` 指向同一最终提交。
