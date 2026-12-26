function render(ctx, frame, ms, A, W, H) {
  const { period, palette } = A.design;
  const a = ms / period * Math.PI * 2;
  ctx.save();
  const sky = ctx.createLinearGradient(0,0,W,H);
  palette.slice(0,5).forEach((color,i)=>sky.addColorStop(i/4,color));
  ctx.fillStyle = sky;
  ctx.fillRect(0,0,W,H);
  function fold(y, tip, colors, phase) {
    const edges = new Path2D();
    const swell = Math.sin(a+phase);
    const curve = Math.cos(a+phase);
    const left = y+100*swell;
    const right = tip+80*curve;
    edges.moveTo(-5,left);
    edges.bezierCurveTo(245+140*curve,left-130,330-150*swell,right+260,W+5,right);
    edges.lineTo(W+5,H+5);
    edges.lineTo(-5,H+5);
    edges.closePath();
    const lens = ctx.createLinearGradient(150,left-250,590,right+370);
    colors.forEach(([at,c])=>lens.addColorStop(at,c));
    ctx.shadowColor='#160e5350';
    ctx.shadowBlur=55;
    ctx.fillStyle=lens;
    ctx.fill(edges);
    ctx.shadowBlur=0;
    ctx.strokeStyle='#ffffff55';
    ctx.lineWidth=1.7;
    ctx.stroke(edges);
  }
  fold(760,60,[[0,'#ffd4a8'],[.22,'#fff2cb'],[.53,'#fa9879'],[.76,'#954272'],[1,palette[6]]],1);
  fold(490,1080,[[0,'#ffe1a6'],[.16,'#ff9d67'],[.32,palette[4]],[.51,'#c13056'],[.64,'#662578'],[1,'#1d1a40']],2.5);
  fold(1170,630,[[0,'#9ee4fc'],[.23,'#338ae7'],[.48,palette[1]],[.78,palette[0]],[1,'#050723']],4.1);
  fold(930,1280,[[0,'#40aaff'],[.23,'#1073ce'],[.52,'#12346d'],[1,'#7bd5ff']],0);
  ctx.restore();
}
