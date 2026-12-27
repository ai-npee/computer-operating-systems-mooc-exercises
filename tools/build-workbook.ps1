param(
 [switch]$All,[switch]$Review,[switch]$Sample,[string[]]$Keys,[switch]$GenerateOnly,[string]$SharedStyle
)
$ErrorActionPreference='Stop'
$Root=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$Latex=Join-Path $Root 'latex'
$ModeCount=([int][bool]$All)+([int][bool]$Review)+([int][bool]$Sample)+([int][bool]$Keys)
if($ModeCount -gt 1){throw 'Choose one of -All, -Review, -Sample, -Keys.'}
$Mode='all';$pyArgs=@('--all')
if($Review){$Mode='review';$pyArgs=@('--review')}
if($Sample){$Mode='sample';$pyArgs=@()}
if($Keys){$Mode='selected';$pyArgs=@('--keys')+$Keys}
& python (Join-Path $PSScriptRoot 'build_workbook.py') @pyArgs
if($LASTEXITCODE){throw 'Extraction or structural validation failed.'}
if($GenerateOnly){return}
if(-not $SharedStyle){$SharedStyle=Join-Path $Latex 'workbook/shared'}
if(-not(Test-Path -LiteralPath (Join-Path $SharedStyle 'exercise-workbook.sty'))){throw 'Shared style not found; restore latex/workbook/shared/ or supply -SharedStyle.'}
$Build=Join-Path $Root ('work/workbook-'+$Mode)
[void][IO.Directory]::CreateDirectory($Build)
$Old=$env:TEXINPUTS
Push-Location -LiteralPath $Latex
try{
 $env:TEXINPUTS=(Resolve-Path -LiteralPath $SharedStyle).Path+[IO.Path]::PathSeparator+$Old+[IO.Path]::PathSeparator
 for($i=1;$i -le 2;$i++){
   & xelatex -interaction=batchmode -halt-on-error "-output-directory=$Build" "-jobname=os-workbook-$Mode" "workbook/$Mode.tex"
   if($LASTEXITCODE){throw "XeLaTeX pass $i failed: $Build/os-workbook-$Mode.log"}
 }
 $Log=[IO.File]::ReadAllText((Join-Path $Build "os-workbook-$Mode.log"))
 if($Log -match 'Missing character|Overfull \\[hv]box|There were undefined references'){throw "Fix render warnings before installing: $Build/os-workbook-$Mode.log"}
 $Pdf=Join-Path $Build "os-workbook-$Mode.pdf"
 & python (Join-Path $PSScriptRoot 'validate_workbook.py') --profile $Mode --pdf $Pdf --install
 if($LASTEXITCODE){throw 'Postflight failed; dist unchanged.'}
}finally{
 $env:TEXINPUTS=$Old; Pop-Location
}
