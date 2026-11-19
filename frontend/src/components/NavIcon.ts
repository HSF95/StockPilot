/**
 * 导航图标：内联 SVG，不引图标库。
 * 项目只用到十来个图标，装一个 @element-plus/icons-vue 反而多一份依赖。
 */
import { h } from 'vue'

const PATHS: Record<string, string> = {
  dashboard:
    'M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z',
  inventory:
    'M20 8l-8-5-8 5v8l8 5 8-5V8zm-8-3l5.5 3.4L12 11.8 6.5 8.4 12 5zM6 10.1l5 3.1v5.6l-5-3.1v-5.6zm7 8.7v-5.6l5-3.1v5.6l-5 3.1z',
  orders:
    'M6 2h9l4 4v16H6V2zm8 1.5V7h3.5L14 3.5zM8 11h8v1.6H8V11zm0 4h8v1.6H8V15z',
  master:
    'M12 2l9 4.5v9L12 20l-9-4.5v-9L12 2zm0 2.2L5.6 7.3 12 10.4l6.4-3.1L12 4.2zM5 8.8v5.7l6 3v-5.7l-6-3zm8 8.7l6-3V8.8l-6 3v5.7z',
  stats: 'M4 20V9h3.5v11H4zm6.2 0V4h3.5v16h-3.5zM16.5 20v-7H20v7h-3.5z',
  config:
    'M12 8.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7zm8.5 4.6v-2.2l-2.1-.4a6.6 6.6 0 0 0-.6-1.5l1.2-1.8-1.6-1.6-1.8 1.2c-.5-.3-1-.5-1.5-.6L13.7 4h-2.2l-.4 2.1c-.5.1-1 .3-1.5.6L7.8 5.5 6.2 7.1l1.2 1.8c-.3.5-.5 1-.6 1.5L4.7 11v2.2l2.1.4c.1.5.3 1 .6 1.5l-1.2 1.8 1.6 1.6 1.8-1.2c.5.3 1 .5 1.5.6l.4 2.1h2.2l.4-2.1c.5-.1 1-.3 1.5-.6l1.8 1.2 1.6-1.6-1.2-1.8c.3-.5.5-1 .6-1.5l2.1-.4z',
  logout: 'M10 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h5v-2H5V5h5V3zm6.6 4.6L15.2 9l2 2H9v2h8.2l-2 2 1.4 1.4L21 12l-4.4-4.4z',
  stocktake:
    'M9 2h6a2 2 0 0 1 2 2v1h2v17H5V5h2V4a2 2 0 0 1 2-2zm6 3V4H9v1h6zM8 10l1.4 1.4L12 8.8l1.4 1.4L8 15.6 5.6 13 8 10zm1 8h7v-1.6H9V18z',
}

export default {
  name: 'NavIcon',
  props: {
    name: { type: String, required: true },
    size: { type: [Number, String], default: 18 },
  },
  setup(props: { name: string; size: number | string }) {
    return () =>
      h(
        'svg',
        {
          width: props.size,
          height: props.size,
          viewBox: '0 0 24 24',
          fill: 'currentColor',
          'aria-hidden': 'true',
          style: 'flex:none',
        },
        [h('path', { d: PATHS[props.name] || PATHS.orders })],
      )
  },
}
