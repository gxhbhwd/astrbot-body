<?php
// 镜像同步：从主站拉文件清单，增减本地 files。主站需提供 ?api=list
$primary='https://gxhbhwd.xyz.ci/';
$list=json_decode(@file_get_contents($primary.'?api=list'),true);
if(!is_array($list)) exit('no list');
$dir=__DIR__.'/files'; if(!is_dir($dir)) mkdir($dir,0755,true);
$want=array();
foreach($list as $f){ $want[$f['name']]=$f; $p=$dir.'/'.$f['name'];
  if(!is_file($p)||filesize($p)!=$f['size']){ @copy($primary.'?dl='.urlencode($f['name']),$p); } }
foreach(scandir($dir) as $n){ if($n[0]!=='.'&&is_file($dir.'/'.$n)&&!isset($want[$n])) unlink($dir.'/'.$n); }
$m=json_decode(@file_get_contents($primary.'?api=meta'),true); if(is_array($m)){ if(isset($m['meta'])) file_put_contents(__DIR__.'/meta.json',json_encode($m['meta'])); if(isset($m['tags'])) file_put_contents(__DIR__.'/tags.json',json_encode($m['tags'])); }
echo 'synced '.count($want);
