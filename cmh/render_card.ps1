param(
    [Parameter(Mandatory=$true)][string]$SceneFile,
    [Parameter(Mandatory=$true)][string]$OutputFile
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationCore, PresentationFramework, WindowsBase
$scene = Get-Content -LiteralPath $SceneFile -Raw -Encoding UTF8 | ConvertFrom-Json
$width = 1080
$height = 1920
$bg = [System.Windows.Media.ColorConverter]::ConvertFromString('#0d1b31')
$gold = [System.Windows.Media.ColorConverter]::ConvertFromString('#f4d397')
$white = [System.Windows.Media.ColorConverter]::ConvertFromString('#ffffff')
$blue = [System.Windows.Media.ColorConverter]::ConvertFromString('#1d344d')
$outline = [System.Windows.Media.ColorConverter]::ConvertFromString('#647d96')
$backgroundBrush = [System.Windows.Media.SolidColorBrush]::new($bg)
$goldBrush = [System.Windows.Media.SolidColorBrush]::new($gold)
$whiteBrush = [System.Windows.Media.SolidColorBrush]::new($white)
$blueBrush = [System.Windows.Media.SolidColorBrush]::new($blue)
$borderPen = [System.Windows.Media.Pen]::new([System.Windows.Media.SolidColorBrush]::new([System.Windows.Media.ColorConverter]::ConvertFromString('#c2a369')),4)
$optionPen = [System.Windows.Media.Pen]::new([System.Windows.Media.SolidColorBrush]::new($outline),2)
$visual = [System.Windows.Media.DrawingVisual]::new()
$dc = $visual.RenderOpen()
$backgroundPath = Join-Path $PSScriptRoot 'assets\quiz_christian_background.png'
$backgroundImage = [System.Windows.Media.Imaging.BitmapImage]::new()
$backgroundImage.BeginInit()
$backgroundImage.CacheOption = [System.Windows.Media.Imaging.BitmapCacheOption]::OnLoad
$backgroundImage.UriSource = [Uri]::new((Resolve-Path -LiteralPath $backgroundPath).Path)
$backgroundImage.EndInit()
$dc.DrawImage($backgroundImage,[System.Windows.Rect]::new(0,0,$width,$height))
$shade = [System.Windows.Media.SolidColorBrush]::new([System.Windows.Media.Color]::FromArgb(105,13,27,49))
$dc.DrawRectangle($shade,$null,[System.Windows.Rect]::new(0,0,$width,$height))
$dc.DrawRoundedRectangle($null,$borderPen,[System.Windows.Rect]::new(45,55,990,1810),40,40)

function Draw-Text($Text,[double]$Top,[double]$BoxHeight,[double]$FontSize,$Brush,[double]$BoxWidth=1000,[string]$FontFamily='Nirmala UI',[string]$Language='ml-IN') {
    $culture = [System.Globalization.CultureInfo]::new($Language)
    $font = [System.Windows.Media.FontFamily]::new($FontFamily)
    $typeface = [System.Windows.Media.Typeface]::new($font,[System.Windows.FontStyles]::Normal,[System.Windows.FontWeights]::SemiBold,[System.Windows.FontStretches]::Normal)
    $formatted = [System.Windows.Media.FormattedText]::new([string]$Text,$culture,[System.Windows.FlowDirection]::LeftToRight,$typeface,$FontSize,$Brush,1.0)
    $formatted.MaxTextWidth = $BoxWidth
    $formatted.MaxTextHeight = $BoxHeight
    $formatted.TextAlignment = [System.Windows.TextAlignment]::Center
    $left = ($width - $BoxWidth) / 2
    $dc.DrawText($formatted,[System.Windows.Point]::new($left,$Top))
    return $formatted.Height
}

switch ($scene.kind) {
    'question' {
        Draw-Text $scene.title 340 110 64 $goldBrush 990 | Out-Null
        $qHeight = Draw-Text $scene.question 470 430 58 $whiteBrush 850
        $top = 470 + $qHeight + 50
        for ($i=0; $i -lt $scene.options.Count; $i++) {
            $y = $top + ($i * 130)
            $rect = [System.Windows.Rect]::new(95,$y,890,100)
            $fill = $blueBrush
            $textBrush = $whiteBrush
            if ($null -ne $scene.highlight) {
                if ($i -eq [int]$scene.highlight) { $fill = $goldBrush; $textBrush = $backgroundBrush }
                else { $textBrush = [System.Windows.Media.SolidColorBrush]::new([System.Windows.Media.ColorConverter]::ConvertFromString('#a9b5c2')) }
            }
            $dc.DrawRoundedRectangle($fill,$optionPen,$rect,24,24)
            Draw-Text ($scene.labels[$i] + '. ' + $scene.options[$i]) ($y+8) 84 45 $textBrush 842 | Out-Null
        }
    }
    'count' {
        Draw-Text $scene.title 300 100 56 $whiteBrush 990 | Out-Null
        Draw-Text ([string]$scene.number) 720 400 300 $goldBrush 990 'Nirmala UI' 'en-US' | Out-Null
    }
    'prompt' {
        Draw-Text $scene.title 720 400 70 $goldBrush 880 | Out-Null
        Draw-Text $scene.comment 1140 180 54 $whiteBrush 880 | Out-Null
    }
    'answer' {
        Draw-Text $scene.title 300 120 76 $goldBrush 990 | Out-Null
        Draw-Text $scene.answer 690 440 70 $whiteBrush 850 | Out-Null
        Draw-Text $scene.reference 1170 90 48 $goldBrush 990 | Out-Null
    }
    default {
        Draw-Text $scene.outro_question 650 100 54 $whiteBrush 990 | Out-Null
        Draw-Text $scene.comment 800 100 58 $goldBrush 990 | Out-Null
        Draw-Text $scene.subscribe 1050 120 60 $whiteBrush 990 | Out-Null
        Draw-Text $scene.brand 1210 70 34 $goldBrush 990 'Segoe UI' 'en-US' | Out-Null
    }
}
$dc.Close()
$bitmap = [System.Windows.Media.Imaging.RenderTargetBitmap]::new($width,$height,96,96,[System.Windows.Media.PixelFormats]::Pbgra32)
$bitmap.Render($visual)
$encoder = [System.Windows.Media.Imaging.PngBitmapEncoder]::new()
$encoder.Frames.Add([System.Windows.Media.Imaging.BitmapFrame]::Create($bitmap))
$stream = [System.IO.File]::Open($OutputFile,[System.IO.FileMode]::Create,[System.IO.FileAccess]::Write)
try { $encoder.Save($stream) } finally { $stream.Dispose() }

