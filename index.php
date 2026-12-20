<?php
if(!isset($_GET['dl'])) session_start(); else { session_start(); session_write_close(); } if($_SERVER['REQUEST_METHOD']=='GET'&&!isset($_GET['dl'])&&!isset($_GET['api'])){header('Cache-Control: public, max-age=60');}
date_default_timezone_set('Asia/Shanghai');
$dir = __DIR__ . '/files';
if (!is_dir($dir)) mkdir($dir, 0755, true);
if (!file_exists($dir.'/.htaccess')) @file_put_contents($dir.'/.htaccess',"php_flag engine off\n<FilesMatch \"\\.(php|phtml|phar|cgi|pl|py|asp|aspx|jsp|shtml|html|htm)$\">\n  Require all denied\n</FilesMatch>\nOptions -ExecCGI -Indexes\n");
if (!file_exists($dir.'/index.html')) @file_put_contents($dir.'/index.html','');
$cfg = __DIR__ . '/config.php';
$hash = null;
if (file_exists($cfg)) { include $cfg; }
$metaFile = __DIR__ . '/meta.json';
$codeFile = __DIR__ . '/codes.json';
$tagFile = __DIR__ . '/tags.json';
function loadJson($f){ if(!file_exists($f)) return array(); $d=json_decode(file_get_contents($f),true); return is_array($d)?$d:array(); }
function saveJson($f,$d){ file_put_contents($f, json_encode($d), LOCK_EX); }
function h($s){ return htmlspecialchars($s, ENT_QUOTES, 'UTF-8'); }
function fmt($b){ $u=array('B','KB','MB','GB'); $i=0; while($b>=1024 && $i<3){$b/=1024;$i++;} return round($b,1).' '.$u[$i]; }
$meta = loadJson($metaFile);
$codes = loadJson($codeFile);
$tags = loadJson($tagFile); if(!$tags) $tags=array('工具','应用','其他');
$now = time();
// 清理过期文件和过期编码
$changed=false;
foreach($meta as $name=>$m){
  if(!empty($m['expire']) && $m['expire'] < $now){
    if(is_file($dir.'/'.$name)) unlink($dir.'/'.$name);
    unset($meta[$name]); $changed=true;
  }
}
if($changed){ saveJson($metaFile,$meta); if(function_exists('notifyMirror')) notifyMirror(); }
$changed=false;
foreach($codes as $k=>$c){ if($c['expire'] < $now){ unset($codes[$k]); $changed=true; } }
if($changed) saveJson($codeFile,$codes);

$msg=''; $newCode='';
if($_SERVER['REQUEST_METHOD']=='GET'&&!isset($_GET['dl'])&&!isset($_GET['api'])){ $ls=__DIR__.'/lastsync.txt'; if(!file_exists($ls)||time()-filemtime($ls)>600){ @file_put_contents($ls,time()); if(function_exists('notifyMirror')) notifyMirror(); } }
function notifyMirror(){ @file_get_contents('https://file-share.go.altare.global/sync.php',false,stream_context_create(array('http'=>array('timeout'=>2)))); }
function doUpload($dir,&$meta,$expire){
  $f=$_FILES['file'];
  if($f['error']!==UPLOAD_ERR_OK) return '上传失败，错误码 '.$f['error'].'（可能文件太大）';
  $name=basename($f['name']);
  $name=preg_replace('/[\\\\\/:*?"<>|]/','_',$name);
  if($name===''||$name[0]==='.') return '文件名不对';
  $ext=strtolower(pathinfo($name,PATHINFO_EXTENSION));
  if(in_array($ext,array('php','phtml','phar','php3','php4','php5','php7','phps','cgi','pl','py','asp','aspx','jsp','jspx','shtml','html','htm','js','mjs','svg','htaccess'),true)) return '这种文件不能上传（怕被拿来攻站）';
  if(file_exists($dir.'/'.$name)){
    $base=pathinfo($name,PATHINFO_FILENAME); $i=1;
    do{ $name=$base.' ('.$i.')'.($ext!==''?'.'.$ext:''); $i++; }while(file_exists($dir.'/'.$name));
  }
  if(!move_uploaded_file($f['tmp_name'],$dir.'/'.$name)) return '上传失败';
  $meta[$name]=array('remark'=>isset($_POST['remark'])?mb_substr(trim($_POST['remark']),0,200):'','tag'=>isset($_POST['tag'])?mb_substr(trim($_POST['tag']),0,30):'','time'=>time(),'expire'=>$expire);
  return '上传成功：'.$name;
}
if($_SERVER['REQUEST_METHOD']==='POST'){
  if($hash===null && isset($_POST['setup'])){
    $p=$_POST['password'];
    if(strlen($p)>=6){ file_put_contents($cfg,"<?php \$hash = '".password_hash($p,PASSWORD_DEFAULT)."';\n"); $_SESSION['admin']=true; $msg='密码已设置，可以上传了'; include $cfg; }
    else $msg='密码至少6位';
  } elseif(isset($_POST['login'])){
    if($hash && password_verify($_POST['password'],$hash)){ $_SESSION['admin']=true; unset($_SESSION['temp']); $msg='已登录'; }
    else $msg='密码不对';
  } elseif(isset($_POST['logout'])){ session_destroy(); header('Location: ./'); exit; }
  elseif(isset($_POST['temp_login'])){
    $code=strtoupper(trim($_POST['code']));
    $k=hash('sha256',$code);
    if(isset($codes[$k]) && empty($codes[$k]['used']) && $codes[$k]['expire']>=$now){ $_SESSION['temp']=$k; unset($_SESSION['admin']); $msg='编码可用，可以上传一个文件'; }
    else $msg='编码不对或已失效';
  } elseif(!empty($_SESSION['admin']) && isset($_POST['gen_code'])){
    $days=intval($_POST['days']);
    if(!in_array($days,array(7,14,30,0))) $days=0;
    $chars='ABCDEFGHJKMNPQRSTUVWXYZ23456789'; $code='';
    for($i=0;$i<8;$i++){ $r=openssl_random_pseudo_bytes(1); $code.=$chars[ord($r)%strlen($chars)]; }
    $codes[hash('sha256',$code)]=array('expire'=>$now+12*3600,'days'=>$days,'used'=>false);
    saveJson($codeFile,$codes);
    $newCode=$code;
    $msg='临时编码已生成，12小时内有效，只能上传一个文件';
  } elseif(!empty($_SESSION['admin']) && isset($_FILES['file'])){
    $msg=doUpload($dir,$meta,0); saveJson($metaFile,$meta); notifyMirror();
  } elseif(!empty($_SESSION['temp']) && isset($_FILES['file'])){
    $k=$_SESSION['temp'];
    if(isset($codes[$k]) && empty($codes[$k]['used']) && $codes[$k]['expire']>=$now){
      $days=intval($codes[$k]['days']);
      $expire=$days>0 ? $now+$days*86400 : 0;
      $msg=doUpload($dir,$meta,$expire);
      if(strpos($msg,'上传成功')===0){ $codes[$k]['used']=true; saveJson($codeFile,$codes); saveJson($metaFile,$meta); unset($_SESSION['temp']); $msg.='，编码已用完'; notifyMirror(); }
    } else { $msg='编码已失效'; unset($_SESSION['temp']); }
  } elseif(!empty($_SESSION['admin']) && isset($_POST['add_tag'])){ $t=mb_substr(trim($_POST['new_tag']),0,30); if($t!==''&&!in_array($t,$tags,true)){$tags[]=$t; saveJson($tagFile,$tags); $msg='标签已添加：'.$t;} else $msg='标签已存在或为空'; } elseif(!empty($_SESSION['admin']) && isset($_POST['set_tag'])){ $name=basename($_POST['set_tag']); if(!isset($meta[$name])) $meta[$name]=array('time'=>filemtime($dir.'/'.$name),'expire'=>0); $meta[$name]['tag']=mb_substr(trim($_POST['tag']),0,30); saveJson($metaFile,$meta); $msg='标签已保存'; } elseif(!empty($_SESSION['admin']) && isset($_POST['set_remark'])){ $name=basename($_POST['set_remark']); if(!isset($meta[$name])) $meta[$name]=array('time'=>filemtime($dir.'/'.$name),'expire'=>0); $meta[$name]['remark']=mb_substr(trim($_POST['remark']),0,200); saveJson($metaFile,$meta); $msg='备注已保存'; }
  elseif(!empty($_SESSION['admin']) && isset($_POST['delete'])){
    $name=basename($_POST['delete']);
    if(is_file($dir.'/'.$name)){ unlink($dir.'/'.$name); unset($meta[$name]); saveJson($metaFile,$meta); $msg='已删除 '.$name; notifyMirror(); }
  }
}
if(isset($_GET['api'])&&$_GET['api']==='meta'){ header('Content-Type: application/json'); echo json_encode(array('meta'=>$meta,'tags'=>$tags)); exit; }
if(isset($_GET['api'])&&$_GET['api']==='list'){ $out=array(); foreach(scandir($dir) as $n){ if($n[0]!=='.'&&is_file($dir.'/'.$n)) $out[]=array('name'=>$n,'size'=>filesize($dir.'/'.$n)); } header('Content-Type: application/json'); echo json_encode($out); exit; }
if(isset($_GET['dl'])){
  $dn=basename($_GET['dl']); if(is_file($dir.'/'.$dn)){ if(!isset($meta[$dn])) $meta[$dn]=array('remark'=>'','time'=>filemtime($dir.'/'.$dn),'expire'=>0); $meta[$dn]['downloads']=(isset($meta[$dn]['downloads'])?$meta[$dn]['downloads']:0)+1; saveJson($metaFile,$meta); }
  $name=basename($_GET['dl']); $path=$dir.'/'.$name;
  if(is_file($path)){
    $size=filesize($path); $start=0; $end=$size-1;
    if(isset($_SERVER['HTTP_RANGE']) && preg_match('/bytes=(\d*)-(\d*)/',$_SERVER['HTTP_RANGE'],$m)){
      if($m[1]!=='') $start=intval($m[1]);
      if($m[2]!=='') $end=min(intval($m[2]),$size-1);
      if($m[1]==='' && $m[2]!=='') $start=max(0,$size-intval($m[2]));
      header('HTTP/1.1 206 Partial Content');
      header('Content-Range: bytes '.$start.'-'.$end.'/'.$size);
    }
    while(ob_get_level()) ob_end_clean();
    header('Accept-Ranges: bytes');
    header('ETag: "'.md5($name.$size.filemtime($path)).'"');
    header('Content-Type: application/octet-stream');
    header('Content-Length: '.($end-$start+1));
    header('Content-Disposition: attachment; filename*=UTF-8\'\''.rawurlencode($name));
    $fp=fopen($path,'rb'); fseek($fp,$start); $left=$end-$start+1;
    while($left>0 && !feof($fp)){ $chunk=fread($fp,min(65536,$left)); echo $chunk; $left-=strlen($chunk); flush(); }
    fclose($fp); exit;
  }
}
$files=array();
foreach(scandir($dir) as $n){ if($n[0]!=='.' && $n!=='index.html' && is_file($dir.'/'.$n)) $files[]=$n; }
$sort=isset($_GET['sort'])?$_GET['sort']:'time_desc';
usort($files,function($a,$b) use($meta,$dir,$sort){
  $ta=isset($meta[$a]['time'])?$meta[$a]['time']:filemtime($dir.'/'.$a);
  $tb=isset($meta[$b]['time'])?$meta[$b]['time']:filemtime($dir.'/'.$b);
  if($sort==='name_asc') return strcasecmp($a,$b);
  if($sort==='name_desc') return strcasecmp($b,$a);
  if($sort==='time_asc') return $ta-$tb;
  return $tb-$ta;
});
// regroup by tag
if(!isset($_GET['tag'])){ $grouped=array(); foreach(array_merge($tags,array('')) as $tg){ foreach($files as $fn){ if((isset($meta[$fn]['tag'])?$meta[$fn]['tag']:'')===$tg) $grouped[]=$fn; } } foreach($files as $fn){ if(!in_array($fn,$grouped,true)) $grouped[]=$fn; } $files=$grouped; }
?>
<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>gxhbhwd 文件分享</title>
<style>
*{box-sizing:border-box}body{font-family:sans-serif;max-width:720px;margin:0 auto;padding:16px;background:#f6f7f9;color:#222}
h1{font-size:22px;margin:8px 0 14px}.card{background:#fff;border-radius:12px;padding:16px;margin:12px 0;box-shadow:0 1px 4px rgba(0,0,0,.08)}
a{color:#1769e0;text-decoration:none;word-break:break-all}
.file{padding:12px 0;border-bottom:1px solid #eee}.file:last-child{border-bottom:0}
.fname{font-size:16px;line-height:1.5}.fmeta{color:#666;font-size:13px;margin-top:4px;line-height:1.6;word-break:break-all}
button{background:#1769e0;color:#fff;border:0;border-radius:8px;padding:9px 16px;font-size:15px}
input,select{padding:9px;border:1px solid #ccc;border-radius:8px;font-size:15px;max-width:100%}
.del{background:#e5484d;padding:5px 12px;font-size:14px;margin-top:6px}
.msg{color:#1769e0}.code{font-size:26px;letter-spacing:3px;font-weight:bold;text-align:center;padding:12px;background:#eef4ff;border-radius:10px;word-break:break-all}
.topbar{display:flex;gap:8px;flex-wrap:wrap}.topbar input{flex:1 1 180px;min-width:0}.topbar select{flex:0 1 auto}
form p{margin:6px 0 10px}.full{width:100%;margin:6px 0}
</style></head><body>
<h1>gxhbhwd 文件分享</h1>
<div class="card" style="background:#fff7e6">公告：如果你也想在本站分享自己的文件，请加 QQ 群 <a href="mqqapi://card/show_pslcard?src_type=internal&version=1&uin=1141025638&card_type=group&source=qrcode"><b>1141025638（点这里加群）</b></a>，进群找群主要临时编码。</div>
<div class="card topbar">
<input id="search" type="search" placeholder="搜索文件名" oninput="filterFiles()">
<select onchange="location.href='?sort='+this.value">
<option value="time_desc" <?php if($sort==='time_desc')echo 'selected';?>>时间：新到旧</option>
<option value="time_asc" <?php if($sort==='time_asc')echo 'selected';?>>时间：旧到新</option>
<option value="name_asc" <?php if($sort==='name_asc')echo 'selected';?>>名称：A到Z</option>
<option value="name_desc" <?php if($sort==='name_desc')echo 'selected';?>>名称：Z到A</option>
</select>
</div>
<div class="card"><b>分类：</b> <a href="./">全部</a><?php foreach($tags as $tg):?> · <a href="?tag=<?=urlencode($tg)?>"><?=h($tg)?></a><?php endforeach;?></div>
<?php if($msg):?><p class="msg"><?=h($msg)?></p><?php endif;?>
<?php if($newCode):?><div class="card"><p>临时编码（只显示这一次）：</p><div class="code"><?=h($newCode)?></div></div><?php endif;?>
<div class="card" id="filelist">
<?php if(!$files):?><p>还没有文件</p><?php endif;?>
<?php $curTag=null; foreach($files as $n): if(isset($_GET['tag']) && (isset($meta[$n]['tag'])?$meta[$n]['tag']:'')!==$_GET['tag']) continue;
  $t=isset($meta[$n]['time'])?$meta[$n]['time']:filemtime($dir.'/'.$n);
  $remark=isset($meta[$n]['remark'])?$meta[$n]['remark']:'';
  $expire=isset($meta[$n]['expire'])?$meta[$n]['expire']:0;
?>
<?php $ft=isset($meta[$n]['tag'])?$meta[$n]['tag']:''; if($ft!==$curTag){$curTag=$ft; echo '<h3 style="margin:14px 0 4px">📁 '.h($ft===''?'未分类':$ft).'</h3>';}?>
<div class="file" data-name="<?=h(mb_strtolower($n))?>">
<div class="fname"><a href="?dl=<?=urlencode($n)?>"><?=h($n)?></a></div>
<div class="fmeta"><button class="del" style="background:#666" onclick="copyLink(this)" data-url="?dl=<?=urlencode($n)?>">复制下载链接</button> <a href="https://file-share.go.altare.global/?dl=<?=urlencode($n)?>">镜像下载</a></div>
<div class="fmeta"><?=fmt(filesize($dir.'/'.$n))?> · 下载 <?=isset($meta[$n]['downloads'])?$meta[$n]['downloads']:0?> 次 · 上传于 <?=date('Y-m-d H:i',$t)?><?php if($expire):?> · 保留到 <?=date('Y-m-d',$expire)?><?php endif;?></div>
<?php if(!empty($meta[$n]['tag'])):?><div class="fmeta">标签：<?=h($meta[$n]['tag'])?></div><?php endif;?><?php if($remark!==''):?><div class="fmeta">备注：<?=h($remark)?></div><?php endif;?>
<?php if(!empty($_SESSION['admin'])):?><form method="post" style="margin-top:6px"><input type="hidden" name="set_remark" value="<?=h($n)?>"><input type="text" name="remark" value="<?=h($remark)?>" placeholder="备注" maxlength="200"> <button class="del" style="background:#666">保存备注</button></form><form method="post"><input type="hidden" name="set_tag" value="<?=h($n)?>"><select name="tag"><option value="">无标签</option><?php foreach($tags as $tg):?><option value="<?=h($tg)?>" <?php if((isset($meta[$n]['tag'])?$meta[$n]['tag']:'')===$tg)echo 'selected';?>><?=h($tg)?></option><?php endforeach;?></select> <button class="del" style="background:#666">保存标签</button></form><form method="post" onsubmit="return confirm('删除这个文件？')">
<input type="hidden" name="delete" value="<?=h($n)?>"><button class="del">删除</button></form><?php endif;?>
</div>
<?php endforeach;?>
<p id="noresult" style="display:none">没有找到相似的文件</p>
</div>
<div class="card">
<?php if($hash===null):?>
<form method="post"><p>首次使用，设置上传密码：</p>
<input class="full" type="password" name="password" required><button name="setup" value="1">设置密码</button></form>
<?php elseif(!empty($_SESSION['admin'])):?>
<form method="post" enctype="multipart/form-data" class="uploadForm"><p>上传文件：</p>
<input class="full" type="file" name="file" accept="*/*" required>
<input class="full" type="text" name="remark" placeholder="备注（选填）" maxlength="200">
<select class="full" name="tag"><option value="">不打标签</option><?php foreach($tags as $tg):?><option value="<?=h($tg)?>"><?=h($tg)?></option><?php endforeach;?></select>
<button>上传</button></form>
<form method="post" style="margin-top:10px"><input type="text" name="new_tag" placeholder="新标签名" maxlength="30"> <button name="add_tag" value="1">添加标签</button></form><form method="post" style="margin-top:10px"><button name="logout" value="1">退出登录</button></form>
<?php elseif(!empty($_SESSION['temp'])):?>
<form method="post" enctype="multipart/form-data" class="uploadForm"><p>临时编码上传（只能传一个文件）：</p>
<input class="full" type="file" name="file" accept="*/*" required>
<input class="full" type="text" name="remark" placeholder="备注（选填）" maxlength="200">
<select class="full" name="tag"><option value="">不打标签</option><?php foreach($tags as $tg):?><option value="<?=h($tg)?>"><?=h($tg)?></option><?php endforeach;?></select>
<button>上传</button></form>
<form method="post" style="margin-top:10px"><button name="logout" value="1">退出</button></form>
<?php else:?>
<form method="post"><p>主账号登录：</p>
<input class="full" type="password" name="password" required><button name="login" value="1">登录</button></form>
<form method="post" style="margin-top:16px"><p>有临时编码？在这里上传：</p>
<input class="full" type="text" name="code" placeholder="输入临时编码" required><button name="temp_login" value="1">使用编码</button></form>
<?php endif;?>
</div>
<div class="card" style="text-align:center">
<p>本站所有文件免费下载，不收费、不设门槛。</p>
<p>如果帮到了你，愿意的话可以自愿赞赏一下，不赞赏也完全没关系，照样下载。</p>
<p>赞赏只是心意，不是购买，也不会影响任何文件的使用。</p>
<img loading="lazy" src="reward.png" alt="赞赏码" style="max-width:260px;width:80%">
</div>
<?php if(!empty($_SESSION['admin'])):?>
<div class="card">
<form method="post"><p>生成临时编码（12小时有效，只能上传一个文件）：</p>
<select class="full" name="days">
<option value="7">文件保留7天</option>
<option value="14">文件保留14天</option>
<option value="30">文件保留30天</option>
<option value="0">文件永久保留</option>
</select>
<button name="gen_code" value="1">生成临时编码</button></form>
</div>
<?php endif;?>
<script>
function filterFiles(){
  var q=document.getElementById('search').value.toLowerCase();
  var items=document.querySelectorAll('#filelist .file'); var shown=0;
  for(var i=0;i<items.length;i++){
    var ok=items[i].getAttribute('data-name').indexOf(q)>-1;
    items[i].style.display=ok?'':'none'; if(ok)shown++;
  }
  document.getElementById('noresult').style.display=(shown===0&&items.length>0)?'':'none';
}
function copyLink(b){var u=location.origin+location.pathname+b.getAttribute("data-url");if(navigator.clipboard){navigator.clipboard.writeText(u).then(function(){b.textContent="已复制";});}else{prompt("复制这个链接",u);}}
document.querySelectorAll('.uploadForm').forEach(function(f){
 f.addEventListener('submit',function(e){ e.preventDefault();
  var bar=document.createElement('div'); bar.innerHTML='<div style="background:#e5e7eb;border-radius:8px;height:18px;overflow:hidden;margin:10px 0"><div id="upbar" style="background:#1769e0;height:100%;width:0%"></div></div><p id="uptext">准备上传…</p>';
  f.appendChild(bar);
  var xhr=new XMLHttpRequest(); var start=Date.now();
  xhr.upload.onprogress=function(ev){ if(ev.lengthComputable){ var pct=Math.round(ev.loaded/ev.total*100); var speed=ev.loaded/((Date.now()-start)/1000)/1048576; var left=speed>0?Math.round((ev.total-ev.loaded)/1048576/speed):0;
   document.getElementById('upbar').style.width=pct+'%';
   document.getElementById('uptext').textContent='上传中 '+pct+'%，已传 '+(ev.loaded/1048576).toFixed(1)+'MB / '+(ev.total/1048576).toFixed(1)+'MB，速度 '+speed.toFixed(2)+'MB/秒，预计剩余 '+left+' 秒'; }};
  xhr.onload=function(){ document.open(); document.write(xhr.responseText); document.close(); };
  xhr.onerror=function(){ document.getElementById('uptext').textContent='上传失败，网络问题'; };
  xhr.open('POST','./'); xhr.send(new FormData(f)); });
});
</script>
</body></html>
