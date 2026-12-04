// 唯一需要改的地方：填你自己的仓库
window.FLOWER = {
  repo:   'cen-zt/flower-gallery',
  branch: 'main',

  // 图片从哪儿取：
  //   'auto'     = 自动判断（推荐）。页面在 GitHub Pages 上就走同源，否则走 jsDelivr
  //   'same'     = 强制同源（只适用于页面和图片在同一个仓库的 Pages 上）
  //   'jsdelivr' = 强制走 CDN
  //   'raw'      = 强制走 raw.githubusercontent（国内常被墙，备而不用）
  cdn:    'auto'
};
