# Lint 報告

| 層級 | 檢查 | 數量 |
|---|---|---:|
| warn | weblate | 2 |

## 未翻譯字串

- account-ui: 3
- admin-ui: 25
- theme-baselogin: 12

## [warn] weblate

- `admin-ui:858` **deleteNodeBody** — end_question：譯文以問號結尾，原文沒有
  - en: Are you sure you want to permanently delete the node "{{node}}"
  - zh: 您確定要永久刪除節點「{{node}}」嗎？
- `admin-ui:859` **deleteConfirmExecutionMessage** — end_stop：原文以句號結尾，譯文沒有
  - en: Are you sure you want to permanently delete the execution "<1>{{name}}</1>".
  - zh: 您確定要永久刪除執行項目「<1>{{name}}</1>」嗎？
