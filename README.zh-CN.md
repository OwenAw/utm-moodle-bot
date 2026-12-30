# UTM Moodle Bot

[English](README.md) | 简体中文

**[5 步安装教程](#安装教程)** · [用 AI 安装](#用-ai-快速安装) · [它会通知什么](#它会通知什么) · [Telegram 指令](#在-telegram-使用)

UTM e-learning 有更新时，用 Telegram 通知你。它在你自己的电脑上运行，只需要 Python 3.9 或更新版本，不会在 Moodle 上提交或发布任何东西。

非官方项目，与 Universiti Teknologi Malaysia 没有关联，也未获其认可。

## 安装教程

大约需要 10 分钟。你需要一台常用的电脑、手机上的 Telegram，以及 UTM e-learning 的账号。不需要会写程序。

### 用 AI 快速安装

如果你有能在电脑上运行指令的 AI 工具，例如 Claude Code、Codex 或 Gemini CLI，把下面这段贴给它。只能聊天的 AI 网页没办法帮你安装，但可以带你走下面的手动步骤。

```text
请帮我在电脑上安装这个 bot：https://github.com/OwenAw/utm-moodle-bot

1. 先读 README，再检查有没有 Python 3.9 或更新版本。安装任何东西之前先问我。
2. 把项目下载到“文档”里一个叫 utm-moodle-bot 的固定文件夹。如果文件夹已经存在，先问我，绝对不要删除或覆盖里面的 data 文件夹。
3. 教我在 Telegram 用 @BotFather 建立自己的 bot，等我说拿到 token 了再继续。
4. 打开一个我可以输入的新终端窗口来运行设置程序：Windows 用 setup.bat，macOS 和 Linux 用 "sh setup.sh"。向我解释它会问的每个问题，由我自己回答。
5. 我说完成后，运行 "python moodle_bot.py status"，告诉我有没有成功。

不要问我 Telegram token 或 UTM 密码，也不要读取、显示或上传 data 文件夹里的任何内容。我只会在设置窗口里输入它们。
```

**不要把 token 或 UTM 密码贴到 AI 聊天里**，就算它问你也不要。只在设置窗口里输入。

### 1. 安装 Python

从 [python.org](https://www.python.org/downloads/) 下载 3.9 或更新版本。

- **Windows：** 如果安装程序显示 “Add python.exe to PATH”，请勾选。
- **macOS：** 装好后，打开“应用程序”里新的 Python 文件夹，双击 `Install Certificates.command`。

### 2. 下载 bot

1. 在这个页面点绿色的 **Code** 按钮，再点 **Download ZIP**。
2. 解压 ZIP，不要直接在压缩包里运行。
3. 把解压后的文件夹放到固定的位置，例如“文档”。自动扫描会记住这个位置。

### 3. 建立你的 Telegram bot

每个人都要用自己的 bot，不要用朋友的。

1. 在 Telegram 打开 [@BotFather](https://t.me/BotFather)（有蓝色勾的那个），发送 `/newbot`。
2. 取一个名字，例如 `My UTM Bot`。
3. 取一个以 `bot` 结尾、还没被用过的用户名，例如 `aminah_utm_bot`。
4. BotFather 会回复一个 **token**，是一长串像 `1234567890:AAE...` 的代码。把它复制下来。它就像密码，不要分享，也不要截图发出去。

### 4. 运行设置程序

- **Windows：** 双击 `setup.bat`。如果 Windows 提示已保护你的电脑，点 **更多信息 → 仍要运行**，但前提是你从这个页面下载。
- **macOS 或 Linux：** 在这个文件夹打开终端，运行 `sh setup.sh`。Linux 需要 systemd。

窗口会用英文依次问你：

| 它要什么 | 怎么做 |
|---|---|
| Bot token | 粘贴 token，按 Enter。**粘贴或输入时画面不会显示任何东西，这是正常的。** |
| 给 bot 发一条消息 | 打开它显示的链接，在 Telegram 按 **Start**。如果显示的名字是你，输入 `y`。 |
| UTM username 和 password | 用 e-learning 的账号。密码同样不会显示，只会发送给 UTM，不会被保存。 |
| 每日总结的时间 | 按 Enter 是早上 8 点，也可以输入其他小时（0-23），不要就输入 `n`。 |
| Save all course files? | 输入 `y` 会下载你的笔记，可能有几百 MB。以后可以更改。 |
| Answer commands in Telegram? | 建议输入 `y`，这样才能使用 `/due` 等指令。 |

### 5. 确认成功

几分钟内，Telegram 会收到 “✅ Watching ... courses” 和即将到来的截止日期。给 bot 发 `/due` 试试看。第一次扫描不会通知 Moodle 上原有的内容，只通知之后的变化。

电脑开着并且已登录系统时，每 2 小时扫描一次。关机期间的变化会在下一次扫描时通知。

### 遇到问题

| 问题 | 解决方法 |
|---|---|
| “Python 3.9 or newer is needed” | 安装 Python（第 1 步），再重新运行设置程序。 |
| “No message arrived” | 重新运行设置程序，并在 3 分钟内给 bot 发消息。 |
| “Login failed” | 确认同样的账号密码能登录 [elearning.utm.my](https://elearning.utm.my)。 |
| bot 没有回复 | 等一分钟，确认电脑开着，再运行 `python moodle_bot.py listener on`。 |
| 找不到 `python` 指令 | Windows 改用 `py`，macOS 和 Linux 改用 `python3`。 |
| 移动了文件夹 | 在新的位置运行 `python moodle_bot.py schedule` 和 `python moodle_bot.py listener on`。 |

可以放心重新运行设置程序，已完成的步骤会跳过。在 Windows 输入指令的方法：用文件资源管理器打开 bot 的文件夹，点地址栏，输入 `cmd`，按 Enter。

还是不行？可以开一个 [issue](https://github.com/OwenAw/utm-moodle-bot/issues)，附上错误信息，但不要包含 token、密码或 `data` 文件夹里的任何内容。

**更新：** 重新下载 ZIP，用里面的文件覆盖旧文件，保留你的 `data` 文件夹。**停用：** 运行 `python moodle_bot.py unschedule`，再删除文件夹。

自动运行功能每天在 Windows 上使用；macOS 和 Linux 目前只跑过自动测试，定时功能如有问题请告诉我们。

## 它会通知什么

- 新的或更新过的笔记、活动、文字通知，以及章节标题下的文字，并附上内容
- 新作业、截止日期改动、作业说明改了哪里，以及截止前 3 天和 1 天的提醒（已提交的不提醒）
- 公告区（Announcements）的新帖子和修改
- 测验前 3 天和 1 天的提醒（已完成一次的不提醒），以及测验日期改动
- 每天一次的未完成作业总结（可选）
- 新学期网站上线、登录过期、连续多次扫描失败，或 Moodle 的某一部分（例如测验或某一门课）一直读不到

开放时间不超过一天的测验按开始时间提醒，更长的按结束时间提醒。

## 在 Telegram 使用

需要先开启监听程序（`python moodle_bot.py listener on`）。bot 只回复你本人。

| 发送 | 作用 |
|---|---|
| `/due` | 查看未来两周没完成的作业和测验 |
| `/scan` | 马上检查 Moodle |
| `/find 关键词` | 搜索已下载课件的内容（见下文） |
| `/mute 名称` | 停止某个作业、测验或整门课的提醒 |
| `/unmute 名称` | 恢复提醒 |
| `/muted` | 查看已静音的项目 |
| `/status` | 查看上次检查 Moodle 的时间，以及哪些部分读不到 |
| `/settings` | 查看设置 |
| `/videos on` 或 `off` | 下载时包含或跳过视频 |
| `/autodownload on` 或 `off` | 每次扫描时自动保存新文件 |
| `/folder` | 查看文件保存在哪里 |
| `/guide 名称` | 作业指南：怎么做、多难、要多久（PDF，见下文） |
| `/draft 名称` | 作业的学习草稿（PDF，见下文） |

名称只需要输入一部分。`/scan` 在后台运行，检查 Moodle 和保存文件时，其他指令照常回复。改动下载设置后，从下一个文件开始生效。如果扫描因为断网而失败，监听程序会在几分钟后自动重试。换成新版的 `moodle_bot.py` 后，监听程序会在约 5 分钟内自动重启，并在 Telegram 告诉你。

## 在电脑上使用

在这个文件夹里运行 `python moodle_bot.py <指令>`。

| 指令 | 作用 |
|---|---|
| `due`、`scan`、`mute`、`unmute`、`muted` | 和 Telegram 里一样 |
| `status` | 显示上次检查 Moodle 的时间，以及哪些部分读不到 |
| `list` | 显示 bot 能看到的所有内容 |
| `digest 8` | 每天 8:00 发送总结；`digest off` 关闭 |
| `download` | 下载你还没有的文件；`--dry-run` 只预览，`--course 名称` 只下载一门课，`--videos off` 不下载视频 |
| `download --folder 路径` | 选择保存位置（默认是用户文件夹里的 `UTM Notes`） |
| `savefolder 路径` | 同上，但不会马上下载；不能在 Telegram 更改，因为 `/get_12` 可以发送里面的文件 |
| `folder 课程 路径` | 使用你自己的课程文件夹，新文件会放进里面的 `Moodle` 子文件夹 |
| `autodownload on` | 每次扫描时自动保存新文件，并在 Telegram 告诉你存在哪里 |
| `calendar` | 取得可以在 Google Calendar 订阅的私人链接 |
| `schedule --hours 4` | 更改扫描间隔（默认 2 小时） |
| `unschedule` | 停止所有自动运行 |
| `login` | 新学期或登录过期时重新登录 |

文件按“学期、课程、章节”存放。如果你把课程文件夹移出学期文件夹，只要名称不变，并且还在下载位置里或它的下一层，新文件就会跟着存进去。下载不会覆盖任何文件。更新过的文件会另存一份，文件名加上日期。

## 作业指南和草稿（可选）

不使用这部分，其他功能照常运行。电脑没有安装 Claude Code 时，这两个指令不会显示。结果会以 PDF 发到 Telegram，PDF 和 LaTeX 源文件也会保存在课程的 `AI Drafts` 文件夹。bot 不会帮你提交。

- `/guide Assignment 2` 帮你自己完成：难度、预计时间、要复习什么、步骤、常见错误，以及到截止日的计划。不会给答案。
- `/draft Assignment 2` 写出第一版：它读到的题目、逐步解法、大纲或代码，以及要核对的地方。

说明：

- 可以在 `|` 后面补充资料或指定语言，例如 `/guide Assignment 2 | 用中文`。
- 需要安装并登录 [Claude Code](https://claude.com/claude-code)，使用你自己的 Claude 账号。Claude 可以读取作业和最多 150 个课程文件，它读到的内容会发送给 Anthropic。
- Claude 只能读取这些文件的临时副本，不能运行指令、上网或修改你的文件。
- 超过 10 页的 PDF 需要 [poppler](https://poppler.freedesktop.org)（`pdftoppm`）。MiKTeX 自带可用的版本，TeX Live 的不能用。
- 生成 PDF 需要 LaTeX（`xelatex`），可安装 [TeX Live](https://tug.org/texlive/) 或 [MiKTeX](https://miktex.org)。没有的话会收到 LaTeX 源文件。
- 内容可能有错，难度和时间只是估计，每一步都要核对。
- **请遵守 UTM 和讲师对 AI 的规定。** 把 AI 写的内容当成自己的作业提交，可能构成学术不端。最后的版本请自己写。

## 搜索课件

`/find residue theorem` 会列出哪些文件的第几页有这个词组（没有的话，就找同一页里包含所有词的），并附上前后文字。点文件旁边的 `/get_12`，bot 就把文件发到你的手机（最大 50 MB）。在电脑上用 `python moodle_bot.py find residue theorem`。

- 搜索范围是下载文件夹和你链接的课程文件夹，支持 PDF、Word、PowerPoint 和文字文件。不使用 AI，只有搜索结果和你要的文件会经过 Telegram。bot 自己的文件夹（里面有 token）不会被搜索或发送。
- 搜索 PDF 需要 `pdftotext`（TeX Live、MiKTeX 和 [poppler](https://poppler.freedesktop.org) 都有），或用 `python -m pip install pypdf` 安装 Python 包。
- 第一次搜索要读取所有文件，可能需要几分钟。之后只读新的和改过的文件。
- 扫描成图片的页面搜不到，数学公式也常常搜不到。旧的 `.doc`、`.ppt` 和其他类型的文件只能按文件名搜索。

## 新学期

UTM 每个学期使用新的网站。bot 每天检查一次，新网站上线时会通知你，到时运行 `login`。旧学期会继续检查 4 周。

## 限制

- 不会通知普通讨论区的帖子，因为大多是同学发的。新开的讨论区会通知，并附上说明。
- 讲师隐藏或锁定的内容，要等开放给你之后才会通知。
- Google Calendar 按自己的时间刷新订阅，通常一天一两次。

## 私人文件

`data/` 里有你的 Telegram token、Moodle token 和扫描记录。拿到 token 的人可以使用你的 bot 或读取你的 Moodle 账号，所以不要分享或上传这个文件夹，也不要把里面的内容贴到 GitHub issue。如果 token 泄露，Telegram 的可以向 @BotFather 发送 `/revoke` 作废；Moodle 的请更改 UTM 密码，并向 UTM e-learning 支持人员查询如何重设 token。

如果使用 `/find`，里面还有课件的文字内容。

错误记录在 `data/bot.log`、`data/listener.log`、`data/draft.log` 和 `data/find.log`。

## 测试

```sh
python test_moodle_bot.py
```

测试使用电脑上的假 Moodle 和假 Telegram，不需要任何账号。

## 致谢

[utm-moodle-watch](https://github.com/dingzy53/utm-moodle-watch)（作者 dingzy53）是一个类似的项目，有更多适合 Linux 和 AI agent 的功能。这里的公告通知和测验提醒受到了它的启发，没有复制它的代码。

## Licence

[MIT](LICENSE)
