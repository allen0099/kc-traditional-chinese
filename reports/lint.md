# Lint 報告

| 層級 | 檢查 | 數量 |
|---|---|---:|
| warn | html | 1 |
| warn | weblate | 4 |

## 未翻譯字串

- account-ui: 3
- admin-ui: 25
- theme-baselogin: 12

## [warn] html

- `theme-baseemail:23` **executeActionsBodyHtml** — 標籤不一致：原文 {'p': 10, 'a': 2}，譯文 {'p': 8, 'a': 2}
  - en: <p>Your administrator has just requested that you update your {2} account by performing the following action(s):</p>{3}<p>Click on the link below to start this process.</p><p><a href="{0}">Link to account update</a></p><p>This link will expire within {4}.</p><p>If you are unaware that your administr…
  - zh: <p>您的管理員剛剛要求您執行以下操作來更新您的 {2} 帳號：{3}。請點選下方連結開始此流程。</p><p><a href="{0}">更新帳號連結</a></p><p>此連結將在 {4} 內失效。</p><p>如果您不知道管理員提出了此要求，請忽略此訊息，您的帳號不會有任何變更。</p>

## [warn] weblate

- `admin-ui:858` **deleteNodeBody** — end_question：譯文以問號結尾，原文沒有
  - en: Are you sure you want to permanently delete the node "{{node}}"
  - zh: 您確定要永久刪除節點「{{node}}」嗎？
- `admin-ui:859` **deleteConfirmExecutionMessage** — end_stop：原文以句號結尾，譯文沒有
  - en: Are you sure you want to permanently delete the execution "<1>{{name}}</1>".
  - zh: 您確定要永久刪除執行項目「<1>{{name}}</1>」嗎？
- `admin-ui:3525` **to** — end_stop：譯文以句號結尾，原文沒有
  - en: to
  - zh: 屬性。為此，請務必使用內建的驗證器來正確驗證大小和值。
- `theme-baseemail:22` **executeActionsBody** — newline_count：換行數不一致（原文 10，譯文 6）
  - en: Your administrator has just requested that you update your {2} account by performing the following action(s):⏎⏎{3}⏎⏎Click on the link below to start this process.⏎⏎{0}⏎⏎This link will expire within {4}.⏎⏎If you are unaware that your administrator has requested this, just ignore this message and noth…
  - zh: 您的管理員剛剛要求您執行以下操作來更新您的 {2} 帳號：{3}。請點選下方連結開始此流程。⏎⏎{0}⏎⏎此連結將在 {4} 內失效。⏎⏎如果您不知道管理員提出了此要求，請忽略此訊息，您的帳號不會有任何變更。
