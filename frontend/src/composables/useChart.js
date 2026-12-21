import { onBeforeUnmount, onMounted } from 'vue'
import * as echarts from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import { GridComponent, LegendComponent, TitleComponent, TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([BarChart, LineChart, PieChart, GridComponent, LegendComponent, TitleComponent, TooltipComponent, CanvasRenderer])

/**
 * ECharts 生命周期管理：resize + dispose，避免切换页面泄漏实例。
 */
export function useChart(containerRef) {
  let chart = null
  let observer = null

  function attachObserver(element) {
    if (observer || typeof ResizeObserver === 'undefined' || !element) return
    observer = new ResizeObserver(() => {
      if (chart && !chart.isDisposed()) chart.resize()
    })
    observer.observe(element)
  }

  function ensure() {
    const element = containerRef.value
    if (!element) return null
    // 容器隐藏（0 宽高）时不初始化，避免出现 0 尺寸图表
    if (!element.clientWidth || !element.clientHeight) return null
    if (!chart || chart.isDisposed()) {
      chart = echarts.init(element)
      attachObserver(element)
    }
    return chart
  }

  function setOption(option) {
    const instance = ensure()
    if (!instance) return false
    instance.setOption(option, true)
    instance.resize()
    return true
  }

  function resize() {
    if (chart && !chart.isDisposed()) chart.resize()
  }

  function dispose() {
    if (observer) {
      observer.disconnect()
      observer = null
    }
    if (chart) {
      chart.dispose()
      chart = null
    }
  }

  onMounted(() => {
    window.addEventListener('resize', resize)
  })

  onBeforeUnmount(() => {
    window.removeEventListener('resize', resize)
    dispose()
  })

  return { setOption, resize, dispose, ensure }
}