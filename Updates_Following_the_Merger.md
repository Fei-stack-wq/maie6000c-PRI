# Updates Following the Merger / 合并后的更新内容

## English

### 1. Connect the complete project workflow

Integrated the frontend, model analysis, semantic grouping and human review into one workflow: import reviews → background analysis → issue grouping → human confirmation or correction → issue follow-up.

### 2. Add model retries and fallback analysis

When a model call fails, the system retries up to twice, allowing three attempts in total. If all attempts fail, it uses keyword rules as a fallback and records the analysis source and failure reason.

### 3. Add batch management

Batches can be stopped, moved to trash, restored or permanently deleted. Stopping retains completed results and cancels unfinished work. Deletion affects only the selected batch, and restoring a batch does not restart cancelled tasks.

### 4. Keep analysis and grouping independent across batches

Each batch stores its own reviews, analysis results, issue groups and human decisions. Uploading the same reviews again does not overwrite another batch's content.

### 5. Improve automatic grouping and human review

Clear model results that pass evidence checks can be assigned automatically. Uncertain results appear in the pending-confirmation section. Users can also correct automatic assignments, and background reruns preserve human decisions.

### 6. Standardize issue categories and grouping rules

Retained five categories: Quality, Delivery, Not as described, User experience and Other. Size and fit complaints, including items being too large or too small, belong to Not as described. Price complaints belong to Other. Added checks to reduce incorrect merging of different specific problems.

### 7. Reorganize the issue group page

Results are displayed by batch → product → category. Within each category, grouped entries appear above entries awaiting confirmation. Category colour labels make the results easier to scan, and reviews involving multiple issues display multiple labels.

### 8. Improve filtering and page interactions

Batch and product selectors support multiple selections or all options. Product options update according to the selected batches. Confirming an assignment preserves the reading position and expanded entries. Missing ratings display “None”.

### 9. Add bilingual UI and test dataset downloads

The workbench supports switching between Chinese and English. The upload page provides downloads for a 50-review Chinese test dataset and a 60-review English test dataset. Both files are included in the repository.

## 中文

### 1. 接通完整项目流程

将前端、大模型分析、语义归组和人工复核连接起来，形成“导入评论 → 后台分析 → 问题归组 → 人工确认或调整 → 问题跟进”的完整流程。

### 2. 完善模型重试和备用分析

模型调用失败时最多再重试两次，共三次机会；仍失败后使用关键词规则备用，并保留分析来源和失败原因。

### 3. 增加批次管理功能

支持中途停止分析、移入回收站、恢复和永久删除。停止后保留已完成结果，取消未完成任务；删除只影响所选批次，恢复不会重新启动已取消任务。

### 4. 实现不同批次独立分析和归组

每个批次分别保存评论、分析结果、问题组和人工决定，重复上传不会覆盖其他批次的内容。

### 5. 完善自动归组与人工复核

明确且通过证据检查的模型结果可以自动归组；不确定的结果进入待确认区域。用户也可以修改已自动归组的内容，后台重跑会保留人工决定。

### 6. 统一问题分类和归组规则

保留质量、物流、描述不符、使用体验、其他五类。尺码偏大、偏小等归入“描述不符”，价格问题归入“其他”，并增加检查，减少不同具体问题被误合并的情况。

### 7. 重新整理问题组页面

按“批次 → 商品 → 类别”分层展示，每类中已归组内容在上、待确认内容在下。增加类别色块，多问题评论显示多个标签。

### 8. 改善筛选和页面操作体验

批次、商品改为支持多选和全部的选择器，商品选项随批次联动。确认归组后保留阅读位置和已展开内容；缺失评分显示“无”。

### 9. 完善中英文界面和测试数据下载

工作台支持中英文切换。上传页增加中文50条、英文60条评论测试集下载链接，文件随仓库一起保存。
