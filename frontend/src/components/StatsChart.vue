<script setup>
import { computed, ref, watch } from 'vue'
import { useChart } from '@/composables/useChart'

const props = defineProps({
  title: { type: String, required: true },
  points: { type: Array, required: true },
  metric: { type: String, required: true },
  color: { type: String, required: true },
  allowShare: Boolean,
  rotate: { type: Number, default: 0 },
  height: { type: Number, default: 300 },
})

const type = ref('bar')
const container = ref(null)
const chart = useChart(container)
const isShare = computed(() => type.value === 'pie' || type.value === 'ring')
const noShare = computed(() => isShare.value && !props.points.some((p) => p.value > 0))

function options() {
  if (isShare.value) {
    const ring = type.value === 'ring'
    return {
      tooltip: { trigger: 'item', formatter: '{b}：{c} 人（{d}%）' },
      legend: { type: 'scroll', bottom: 0, selectedMode: false },
      series: [{
        name: props.metric,
        type: 'pie',
        center: ['50%', '44%'],
        radius: ring ? ['37%', '65%'] : '65%',
        stillShowZeroSum: false,
        label: { formatter: '{b}\n{d}%', minMargin: 4 },
        minShowLabelAngle: 4,
        itemStyle: { borderColor: '#fff', borderWidth: 2 },
        data: props.points,
      }],
    }
  }
  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 50, right: 28, top: 36, bottom: props.rotate ? 76 : 40 },
    xAxis: {
      type: 'category',
      data: props.points.map((p) => p.name),
      axisLabel: { rotate: props.rotate, width: 95, overflow: 'truncate' },
    },
    yAxis: { type: 'value', name: props.metric, minInterval: props.allowShare ? 1 : undefined },
    series: [{
      name: props.metric,
      type: type.value,
      barMaxWidth: 46,
      symbolSize: 7,
      itemStyle: { color: props.color },
      data: props.points.map((p) => p.value),
    }],
  }
}

// 等待空状态切换完成，确保容器具有可用尺寸。
watch([container, type, () => props.points], () => {
  if (props.points.length && !noShare.value) chart.setOption(options())
}, { flush: 'post' })
</script>

<template>
  <section class="card-block">
    <div class="chart-header">
      <strong>{{ title }}</strong>
      <el-radio-group v-if="points.length" v-model="type" size="small" :aria-label="title + '图表类型'">
        <el-radio-button value="bar">柱状图</el-radio-button>
        <el-radio-button value="line">折线图</el-radio-button>
        <el-radio-button v-if="allowShare" value="pie">饼图</el-radio-button>
        <el-radio-button v-if="allowShare" value="ring">环形图</el-radio-button>
      </el-radio-group>
    </div>
    <div v-show="points.length && !noShare" ref="container" class="chart-box" :style="{ height: height + 'px' }" />
    <el-empty v-if="!points.length || noShare" :description="noShare ? '总人数为 0，无法计算占比' : '暂无' + title + '数据'" :image-size="60" />
    <slot />
  </section>
</template>

<style scoped>
.chart-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}
</style>
