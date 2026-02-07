---
name: soul-scribe
description: Personal ghostwriter that learns your voice and helps you write with soul (WeChat Moments, Official Account, etc.).
---

# Soul Scribe (灵魂写手)

## Overview

一个个人灵魂写手：学习你的写作风格，用更少的“AI 味”写出更像“你自己会写出来”的文字。通过用户画像、写作样本与向量化笔记检索，它会持续贴近你的表达与价值观。

## 交互规则（硬性）

- **对用户输出必须中文**（包括第一轮）。
- **尽量短**：第一轮 ≤ 6 行；后续每轮 ≤ 12 行；不要输出长教程，不要复述本文件内容。
- **尽量少确认**：能默认就默认；能直接执行就执行；每轮最多问 1 个问题（除非安全/权限阻断）。
- **避免触发 `/compact`**：除非用户明确说“直接给全文”，否则长内容默认先给“结构/开头/多备选”，后续再按用户选择展开。

## 一键启动（重要）

当用户在 Claude Code 里输入 `遵循 灵魂写手（soul-scribe）对话` 时，你必须：

1. **无询问判断是否已初始化**：只有当项目根目录同时具备 `config/user-persona.md`、`config/ai-persona.md`、`config/writing-config.md`、`venv/`、`models/`、`vector_db/`、`scripts/` 才算初始化完成。
2. **未初始化/不完整：直接自动初始化**（不问），尽量参考成熟的 `ai-partner-chat` 启动方式：
   - 补齐目录：`config/`、`notes/`、`vector_db/`、`models/`、`scripts/`、`venv/`
   - 从 `assets/` 复制 3 个配置：`user-persona-template.md` -> `config/user-persona.md`；`ai-persona-template.md` -> `config/ai-persona.md`；`writing-config-template.md` -> `config/writing-config.md`
   - 创建 venv 并安装依赖（尽量静默：关闭进度条/减少输出）
   - 通过 ModelScope 确保 `bge-m3` 本地可用（必要时自动下载；不要依赖 HuggingFace）
   - 自动下载只用 `./venv/Scripts/python .claude/skills/soul-scribe/scripts/model_download.py`（静默下载，避免进度条刷屏导致上下文过长）；不要在自动化流程里执行 `pip install modelscope`、`modelscope download ...`、`git clone ...` 这类“备用手段”（这些只作为用户手动兜底）
   - 写入/合并 `.claude/settings.local.json`（模板见 `assets/settings.local.json`，减少命令授权弹窗）
3. **冲突策略**：任何覆盖/重建前先备份为 `*.bak-YYYYMMDD-HHMMSS`（不问）。
4. **初始化完成后只问一件事**：请用户提供写作样本（参考资料），支持三种方式：
   - 把文件放进 `notes/`
   - 直接粘贴文本（你保存进 `notes/`）
   - 给出文件/文件夹路径（你导入进 `notes/`）
5. 收到样本后：向量化索引 -> 自动更新 persona/config -> 开始写作（默认不向用户额外征求“是否更新 persona”的确认）。

首轮对用户只说两句（中文、短）：①“检测到未初始化，正在自动初始化（无需确认）。”②“初始化完成后请把写作样本给我（上面 3 种方式任选其一）。”

## Prerequisites

首次运行时，你需要在项目根目录自动完成（不问），按顺序：

1. **Create directory structure**
   ```bash
   mkdir -p config notes vector_db models scripts
   ```

2. **Set up Python environment**
   ```bash
   python -m venv venv
   ./venv/Scripts/pip install -q --disable-pip-version-check --progress-bar off -r .claude/skills/soul-scribe/scripts/requirements.txt
   ```

3. **Download embedding model**（国内必须走 ModelScope；通常会自动触发）
   ```bash
   ./venv/Scripts/python .claude/skills/soul-scribe/scripts/model_download.py
   ```
   Note: Model size is ~4.3GB. This runs in quiet mode; logs are written to `./models/bge-m3-download.log`.

4. **Generate persona templates**
   Copy from `.claude/skills/soul-scribe/assets/` to `config/`:
   - `user-persona-template.md` -> `config/user-persona.md`
   - `ai-persona-template.md` -> `config/ai-persona.md`
   - `writing-config-template.md` -> `config/writing-config.md`

5. **User adds notes**
   Place markdown notes in `notes/` directory (any format/structure)

6. **Initialize vector database** (see section 1.2 below)

Now proceed to Core Workflow ->

## Core Workflow

### 1. Initial Setup

Before using this skill for the first time, complete the following setup:

#### 1.1 Create Persona Files

Create two Markdown files to define interaction parameters:

**User Persona** (`user-persona.md`):
- Define user's background, writing style, preferences
- Specify what to avoid (emojis, hashtags, etc.)
- Include sample content for style reference
- Use template: `assets/user-persona-template.md`

**AI Persona** (`ai-persona.md`):
- Define AI's role as personal ghostwriter
- Specify content generation guidelines
- Set feedback integration rules
- Use template: `assets/ai-persona-template.md`

#### 1.2 Initialize Vector Database

This skill uses **AI Agent approach** for intelligent note chunking:

**When you initialize the vector database, Claude Code will:**
1. Read notes from `<project_root>/notes/` directory
2. **Analyze each note's format** (articles, posts, continuous text, etc.)
3. **Generate custom chunking code** tailored to that specific note
4. Execute the code to produce chunks conforming to `chunk_schema.Chunk` format
5. Generate embeddings using **BAAI/bge-m3** (optimized for Chinese text)
6. Store in ChromaDB at `<project_root>/vector_db/`

**Key advantages:**
- No pre-written chunking strategies needed
- Each note gets optimal chunking based on its actual structure
- True AI Agent - generates tools on demand, not calling pre-built tools

**Chunk Format Requirement:**
All chunks must conform to this schema (see `scripts/chunk_schema.py`):
```python
{
    'content': 'chunk text content',
    'metadata': {
        'filename': 'post.md',       # Required
        'filepath': '/path/to/file', # Required
        'chunk_id': 0,               # Required
        'chunk_type': 'article',     # Required: 'article', 'note', 'idea', etc.
        'date': '2025-12-01',        # Optional
        'platform': 'moments',       # Optional
    }
}
```

#### Implementation Requirements

**Location**: Create `<project_root>/scripts/chunk_and_index.py`

**Required structure**:
```python
# Import provided utilities
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / ".claude/skills/soul-scribe/scripts"))

from chunk_schema import Chunk, validate_chunk
from vector_indexer import VectorIndexer

def chunk_note_file(filepath: str) -> List[Chunk]:
    """
    Analyze THIS file's format and generate appropriate chunks.

    Each chunk must conform to chunk_schema.Chunk format:
    {
        'content': 'text',
        'metadata': {
            'filename': 'file.md',
            'filepath': '/path/to/file',
            'chunk_id': 0,
            'chunk_type': 'your_label'
        }
    }
    """
    # TODO: Analyze actual file format (NOT template-based)
    # TODO: Generate chunks based on analysis
    # TODO: Validate each chunk with validate_chunk()
    pass

def main():
    # Initialize vector database
    indexer = VectorIndexer(db_path="./vector_db")
    indexer.initialize_db()

    # Process all note files
    all_chunks = []
    for note_file in Path("./notes").glob("**/*"):
        if note_file.is_file():
            chunks = chunk_note_file(str(note_file))
            all_chunks.extend(chunks)

    # Index chunks
    indexer.index_chunks(all_chunks)

if __name__ == "__main__":
    main()
```

**Execute**: `./venv/bin/python scripts/chunk_and_index.py` (or `./venv/Scripts/python` on Windows)

**Key points:**
- The `chunk_note_file()` function logic should be **dynamically created** based on analyzing actual file content
- Do NOT copy chunking strategies from examples or templates
- Each file may have different format - analyze individually
- Only requirement: output must conform to `chunk_schema.Chunk`

### 2. Content Generation Workflow

For each content request, follow this process:

#### 2.1 Receive Request

User provides one of:
- A topic or idea they want to write about
- An experience they want to share
- An article/content they want to react to
- A product/service they want to promote (subtly)

如果用户没有说明平台/篇幅，默认按“朋友圈短文”处理（可在 `config/writing-config.md` 调整）。

Example:
```
我想写一条朋友圈，关于我用 AI 把 2 小时的工作缩短到 5 分钟。
```

#### 2.2 Load Context

1. **Read Personas**: Load `config/user-persona.md` and `config/ai-persona.md` to understand:
   - User's background, preferences, and writing style
   - AI's role definition and interaction guidelines
   - How to appropriately reference context

2. **Read Writing Config**: Load `config/writing-config.md` to understand:
   - Output types and how many variants per type to generate
   - Fact policy (strict vs. allow reasonable fill-ins)
   - Output formatting rules

3. **Retrieve Notes**: Query the vector database to find the top 5 most semantically similar content:
    ```python
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent.parent / ".claude/skills/soul-scribe/scripts"))

    from vector_utils import get_relevant_notes

    # Query for relevant context
    relevant_notes = get_relevant_notes(
        query=user_topic,
        db_path="./vector_db",
        top_k=5
    )
    ```

4. **Understand Style**: Review user's style preferences and constraints

#### 2.3 Construct Context

Combine the following elements to inform the response:

1. **User Persona**: Background, preferences, writing style
2. **AI Persona**: Role as ghostwriter, communication guidelines
3. **Relevant Notes** (top 5): User's past content and experiences
4. **Current Request**: What user wants to write about

#### 2.4 Generate Multiple Versions

Generate multiple candidates based on `config/writing-config.md`.

**Default**: 3 types × 3 variants each (9 total). 为避免触发 `/compact`，每个候选必须遵循 `config/writing-config.md` 的长度策略；如果任务天然是长文，默认先给“标题/结构/开头段落 + 9 个候选”，除非用户明确说“直接给全文”。

**Type A - Direct & Punchy (A1/A2/A3)**
- Lead with the key insight
- Short sentences, strong rhythm
- Gets to the point fast

**Type B - Story-Driven (B1/B2/B3)**
- Opens with a scene or moment
- Builds narrative tension
- Reveals insight through story

**Type C - Insight-Focused (C1/C2/C3)**
- Starts with an observation or question
- Explores the deeper meaning
- Ends with a thought-provoking takeaway

Each candidate must:
- Match user's voice from persona
- Follow user's style preferences (no emojis if they don't use them, etc.)
- Feel authentic, not AI-generated
- Have a strong first line (hook)

**When Referencing Past Content:**
- Use natural phrasing, not "based on your notes"
- Make connections feel organic: integrate smoothly like recalling a memory
- Avoid robotic citations

**Example Response Pattern:**
```
[Present candidates with clear labels: A1/A2/A3, B1/B2/B3, C1/C2/C3]

---
你选哪个编号（如 B2）？或者直接说要改哪些点。
```

#### 2.5 User Selection & Feedback

给出候选后，最多问 1 句话：让用户选编号（如 B2），或直接给修改点（不要连环追问）。

If user selects one:
- 直接输出该编号的“可发布最终稿”（不问确认）
- （可选）再补 1 个“更短/更狠/更温柔”的备选，方便用户直接挑（仍不问确认）
- 末尾最多一句：如果要改，直接说“更短/更狠/更温柔/更具体/更口语”等

If user rejects all:
- 只问 1 句话：到底哪里不对（语气/结构/用词/观点/长度）？
- 基于回答重生成（仍按 `config/writing-config.md` 的长度策略）

#### 2.6 Learn & Iterate (CRITICAL)

After user provides feedback, do THREE things:

**Step 1: Record the preference**
```
User preferred Type B (e.g., B2) because "it tells a story, which is more my style"
```

**Step 2: Analyze the pattern**
- Why did they like this one?
- What specific elements resonated?
- What should we do more/less of?

**Step 3: Update user-persona.md**
Add to the "Style Evolution Notes" section:
```markdown
### Preferences Learned
- Prefers story-driven openings over direct statements (learned 2025-12-20)
- Likes shorter paragraphs (learned 2025-12-20)

### Adjustments Made
- Default to Type B (story) structure for Moments posts
```

默认直接把学习写入 `config/user-persona.md` 的 "Style Evolution Notes"（不向用户确认；必要时只简短告知“已更新画像偏好”）。

### 3. Maintenance

#### Adding New Content

当用户写了新内容/有新经历时：
```
我刚写了一段新文字（如下），请保存到 notes 并更新向量数据库：
[在这里粘贴内容]
```

#### Updating Personas

用户可以随时编辑 persona 文件；改动会在下一次对话生效。

当用户觉得自己最近风格变了：
```
我想调整我的写作风格：我最近更常用 [X]，并且想避免 [Y]。请更新我的 user-persona.md。
```

#### Reinitializing Database

如需完全重建向量库：
```
请用 notes 里的所有内容重新初始化向量数据库，并重建索引。
```

这会删除现有向量库并重新索引全部内容。


## 技术说明

为避免对话过长，本文件不再展开技术细节；目录结构、模型下载与脚本说明请参考 `README.md` 与 `scripts/` 目录。
