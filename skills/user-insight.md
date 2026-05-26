---
name: user-insight
description: 用户洞察分析标准流程——从数据探索到结论输出
triggers:
  - 用户洞察
  - 用户画像
  - 用户分群
  - 留存下降
  - 留存率
  - 流失分析
  - 用户趋势
  - 转化率
  - 用户行为
  - 数据分析
  - 趋势预测
---

# 用户洞察分析流程

## 1. 数据探索
- 先委派 data_explorer 子 Agent：调用 ds_list_tables → ds_get_schema → ds_query
- 确认数据范围（日活/留存/渠道/订单等表是否可用）、数据质量是否达标

## 2. 分析执行
根据用户具体需求，选择分析路径：

### 留存分析
委派 analyst：an_retention_analysis + an_trend_analysis + an_cohort_comparison

### 用户分群
委派 analyst：an_user_segmentation，按渠道/城市/设备等维度拆解，输出各群特征

### 漏斗分析
委派 analyst：an_funnel_analysis，定位转化瓶颈

### 趋势分析
委派 analyst：an_trend_analysis，观察核心指标的日级变化

## 3. 根因挖掘
- 委派 researcher 子 Agent：search_knowledge("留存下降原因") + 相关查询
- 交叉验证：数据指标 + 知识库案例 → 确认根因

## 4. 预测预警
- 委派 predictor 子 Agent：pr_forecast_metric + pr_anomaly_detection + pr_correlation_analysis
- 输出预测趋势、异常点、关键驱动因素

## 5. 结论输出
- 汇总所有子 Agent 结果
- 按「数据概况 → 异常定位 → 根因分析 → 趋势预测 → 行动建议」结构输出
- 每个结论必须有具体数字支撑
- 预测类结论须标明置信度/置信区间
