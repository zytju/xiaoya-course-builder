# 小雅智慧课程建设 · Xiaoya Course Builder

把一门课程从大纲、旧课件和零散资源，做成学生能进入、能练习、能交作品、能获得反馈的学习单元。适合高校教师用 Codex 在科大讯飞小雅平台建课、改课和排查问题。

**第一次用，先读 [12 次调整与复验](.agents/skills/xiaoya-course-builder/references/iterations.md)。** 从环境地质类课程提炼，包含样章为什么返工、看图讲稿如何校订、知识库为什么会串题，以及文件检查通过后为什么还要实际放映。

## 直接调用

在能读取本仓库的工作区打开项目，选择 `$xiaoya-course-builder`。也可以请支持安装 GitHub Skill 的客户端按下面的路径安装到个人环境。

```text
请从 https://github.com/zytju/xiaoya-course-builder 的 main 分支安装
.agents/skills/xiaoya-course-builder，安装后检查能否识别 $xiaoya-course-builder。
```

若客户端没有安装入口，可直接让助手读取 [SKILL.md](.agents/skills/xiaoya-course-builder/SKILL.md) 及同目录下的配套文件。只有这个子目录是 Skill，请保留内部相对路径。真实课程工作目录放在公开仓库之外。

### 新建一门课

> 用 $xiaoya-course-builder 根据我提供的《城市交通》大纲、教材和旧课件建课。先核对理论和实践学时，选一个最容易误判的单元。做一节可试教的样章，给出逐页讲稿、投屏与复习材料、个人任务、评分依据和验收台账。先保留本地草稿。

### 继续上次建设

> 用 $xiaoya-course-builder 读取现有台账，只修订变更涉及的章节。检查新增页面与讲稿、互动入口、PDF、题库和图谱引用是否一致，列出哪些版本需要回到小雅复验。

### 排查平台问题

> 用 $xiaoya-course-builder 检查星光助教为什么在指定文件时能答对，全库却串题。用同一问题对照，修订检索卡并回测。区分服务故障、资料绑定、检索和回答问题，不发布学生任务。

## 建课时查哪一份

| 要解决的问题 | 可直接使用的内容 |
| --- | --- |
| 学生听懂了，换个条件还会做吗 | [45 分钟样章与逐页讲稿、实践、故障记录卡](.agents/skills/xiaoya-course-builder/references/pilot.md) |
| 资料齐全，学生为什么还走不通 | [图谱、题库、观看、助教与按角色验收](.agents/skills/xiaoya-course-builder/references/platform.md) |
| 遇到旧课件整页图片、答案提前显示、AI 读图出错或跳转失败 | [12 个案例的现象、改法与复测](.agents/skills/xiaoya-course-builder/references/iterations.md) |
| 建课期间哪些检查容易漏 | [18 项验收](.agents/skills/xiaoya-course-builder/assets/checks.tsv) 和 [8 类助教模拟提问](.agents/skills/xiaoya-course-builder/assets/assistant.tsv) |

## 可选的本地工具

在仓库根目录运行。Python 3.9 及以上，核心脚本仅使用标准库。下列课程名称、学时和文件名均为示例。`init` 只创建新目录，避免覆盖原数据。

```sh
SKILL=".agents/skills/xiaoya-course-builder"
WORK="../private-course"
python3 "$SKILL/scripts/course.py" init "$WORK" --title "城市交通" --theory 12 --practice 4 --minutes 45
python3 "$SKILL/scripts/course.py" check "$WORK" --pilot
python3 "$SKILL/scripts/course.py" check "$WORK"
```

生成课程配置和单元、题库索引、变更、验收、助教五张 CSV 表。空白台账返回待办是预期行为。样章模式允许只分配部分学时。跨课程复用时重新核对学时、考核和权限。

```sh
python3 "$SKILL/scripts/audit_slides.py" --role teacher "$WORK/教师讲稿.pptx"
python3 "$SKILL/scripts/audit_slides.py" --role screen "$WORK/投屏.pptx" --pdf "$WORK/复习.pdf"
python3 -m unittest discover -s tests -v
```

PDF 页数比对需要可选依赖 `pypdf`。课件检查按实际放映顺序定位，核对备注、隐藏页、GIF 引用、链接目标、批注和嵌入文件风险。退出码 0 表示结构检查无报错，1 表示错误，2 表示有待核项或命令参数错误。脚本不连接小雅，也不执行网页或放映。真正的动画效果、可见答案、知识库回答、学生权限和学习效果要另行核验。

## 使用范围

本项目由教学实践独立整理，与平台官方无隶属关系。操作入口和配额以本校页面为准。外部模型、积分消费、正式发布、替换或删除动作需符合本次授权。只在私有环境处理课程原件、账号信息、教师讲稿、未发布答案和学生作品。

[MIT License](LICENSE) 适用于本项目代码及配套文档。教材、课件、平台内容和第三方素材不在本仓库中。
