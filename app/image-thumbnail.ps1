param([Parameter(Mandatory=$true)][string]$Source,[Parameter(Mandatory=$true)][string]$Output,[int]$Size=180)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$image=$null;$bitmap=$null;$graphics=$null
try {
    $image=[Drawing.Image]::FromFile($Source)
    $ratio=[Math]::Min($Size/[double]$image.Width,$Size/[double]$image.Height)
    $width=[Math]::Max(1,[int][Math]::Round($image.Width*$ratio));$height=[Math]::Max(1,[int][Math]::Round($image.Height*$ratio))
    $bitmap=[Drawing.Bitmap]::new($width,$height)
    $graphics=[Drawing.Graphics]::FromImage($bitmap)
    $graphics.InterpolationMode=[Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $graphics.DrawImage($image,0,0,$width,$height)
    $bitmap.Save($Output,[Drawing.Imaging.ImageFormat]::Png)
} finally {
    if($graphics){$graphics.Dispose()};if($bitmap){$bitmap.Dispose()};if($image){$image.Dispose()}
}
