# -*- coding: utf-8 -*-
__author__ = 'Patana Rattananavathong'
__doc__ = 'Generate an AI-rendered image from the current 3D view using Gemini API.'

import clr
import os
import json
import tempfile

clr.AddReference('System')
clr.AddReference('System.Net.Http')
clr.AddReference('PresentationFramework')
clr.AddReference('PresentationCore')
clr.AddReference('WindowsBase')

from System import Convert, Environment, Uri, DateTime, Action, TimeSpan
from System.IO import File, Path
from System.Net.Http import HttpClient, StringContent
from System.Text import Encoding
from System.Diagnostics import Process
from System.Threading import Thread, ThreadStart, ApartmentState
from System.Collections.Generic import List

import System.Windows as SW
from System.Windows import Window, Thickness, FontWeights
from System.Windows.Controls import (
    StackPanel, TextBox, Button, Label,
    Image as WPFImage, Border, ComboBox,
    ScrollBarVisibility, 
    #TextWrapping, 
    Orientation
)
from System.Windows.Media import Brushes, Stretch
from System.Windows.Media.Imaging import BitmapImage, BitmapCacheOption

from Autodesk.Revit.DB import (
    FilteredElementCollector, View3D,
    ImageExportOptions, ZoomFitType, ImageResolution,
    FitDirectionType, ExportRange, ImageFileType, ElementId
)
from pyrevit import forms

# ── Revit context ──────────────────────────────────────────────────────────────
uidoc = __revit__.ActiveUIDocument
doc   = uidoc.Document

# ── Config ─────────────────────────────────────────────────────────────────────
GEMINI_MODEL    = "gemini-2.5-flash-image"# "gemini-3.1-flash-image-preview"
DOWNLOADS_FOLDER = Path.Combine(
    Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Downloads"
)
CONFIG_PATH = Path.Combine(
    Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
    ".ai_render_config.json"
)

def load_api_key():
    try:
        if File.Exists(CONFIG_PATH):
            data = json.loads(File.ReadAllText(CONFIG_PATH))
            return data.get("gemini_api_key", "")
    except Exception:
        pass
    return os.environ.get("GEMINI_API_KEY", "")

def save_api_key(key):
    try:
        File.WriteAllText(CONFIG_PATH, json.dumps({"gemini_api_key": key}))
    except Exception:
        pass

# ── Helpers ────────────────────────────────────────────────────────────────────
def get_3d_views():
    views = FilteredElementCollector(doc).OfClass(View3D).ToElements()
    return [v for v in views if not v.IsTemplate]

def export_view_to_temp(view):
    temp_dir = tempfile.gettempdir()
    prefix = "ai_render_export"

    for f in os.listdir(temp_dir):
        if f.startswith(prefix):# and f.endswith(".jpg"):
            try:
                os.remove(os.path.join(temp_dir, f))
            except Exception:
                pass

    options = ImageExportOptions()
    options.ZoomType = ZoomFitType.FitToPage
    options.PixelSize = 1024
    options.ImageResolution = ImageResolution.DPI_72
    options.FitDirection = FitDirectionType.Horizontal
    options.ExportRange = ExportRange.SetOfViews

    ids = List[ElementId]()
    ids.Add(view.Id)
    options.SetViewsAndSheets(ids)
    options.FilePath = os.path.join(temp_dir, prefix)
    options.HLRandWFViewsFileType = ImageFileType.PNG

    doc.ExportImage(options)

    for f in os.listdir(temp_dir):
        if f.startswith(prefix):# and f.endswith(".jpg"):
            return os.path.join(temp_dir, f)

    raise Exception("Export failed - JPG file not found in temp folder.")

def call_gemini_api(api_key, prompt, image_path):
    image_bytes = File.ReadAllBytes(image_path)
    image_b64   = Convert.ToBase64String(image_bytes)

    url = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent".format(GEMINI_MODEL)

    payload = json.dumps({
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": "image/png", "data": image_b64}}
            ]
        }],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
        }
    })

    client = HttpClient()
    client.Timeout = TimeSpan.FromSeconds(120)
    if not client.DefaultRequestHeaders.Contains("x-goog-api-key"):
            client.DefaultRequestHeaders.Add("x-goog-api-key", api_key)
    content = StringContent(payload, Encoding.UTF8, "application/json")
    try:
        response      = client.PostAsync(url, content).Result
        response_text = response.Content.ReadAsStringAsync().Result

        if not response.IsSuccessStatusCode:
            raise Exception("API Error {}: {}".format(
                int(response.StatusCode), response_text[:400]
            ))

        result = json.loads(response_text)
        output_b64 = result['candidates'][0]['content']['parts'][0]['inlineData']['data']
        return Convert.FromBase64String(output_b64)
    except Exception as e:
        raise Exception("No image in response: " + response_text[:300])
    

# ── Dialog ─────────────────────────────────────────────────────────────────────
class AIRenderWindow(Window):

    def __init__(self, views_3d):
        self.views_3d           = views_3d
        self.exported_image_path = None
        self._render_result      = None

        self.Title = "AI Render by maipatana (ใหม่พัฒนา)"
        self.Width  = 540
        self.Height = 700
        self.WindowStartupLocation = SW.WindowStartupLocation.CenterScreen
        self.ResizeMode = SW.ResizeMode.CanResize

        root = StackPanel()
        root.Orientation = Orientation.Vertical
        root.Margin = Thickness(12)

        # ── View selector ────────────────────────────────────────────────────
        self._label(root, "3D View")
        self.combo_view = ComboBox()
        self.combo_view.Margin = Thickness(0, 2, 0, 10)
        for v in views_3d:
            self.combo_view.Items.Add(v.Name)
        self.combo_view.SelectedIndex = 0
        self.combo_view.SelectionChanged += self.on_view_changed
        root.Children.Add(self.combo_view)

        # ── Preview image ────────────────────────────────────────────────────
        self._label(root, "Preview")
        border = Border()
        border.BorderBrush     = Brushes.LightGray
        border.BorderThickness = Thickness(1)
        border.Height          = 260
        border.Margin          = Thickness(0, 2, 0, 4)
        self.img_preview = WPFImage()
        self.img_preview.Stretch = Stretch.Uniform
        border.Child = self.img_preview
        root.Children.Add(border)

        btn_export = Button()
        btn_export.Content = "Export View Preview"
        btn_export.Height  = 28
        btn_export.Margin  = Thickness(0, 0, 0, 10)
        btn_export.Click  += self.on_export_clicked
        root.Children.Add(btn_export)

        # ── Prompt ───────────────────────────────────────────────────────────
        self._label(root, "Prompt")
        self.txt_prompt = TextBox()
        self.txt_prompt.Height                   = 80
        #self.txt_prompt.TextWrapping             = TextWrapping.Wrap
        self.txt_prompt.AcceptsReturn            = True
        self.txt_prompt.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        self.txt_prompt.Text    = "Render this architectural 3D view in a photorealistic style with natural lighting."
        self.txt_prompt.Padding = Thickness(6)
        self.txt_prompt.Margin  = Thickness(0, 2, 0, 10)
        root.Children.Add(self.txt_prompt)

        # ── API Key ──────────────────────────────────────────────────────────
        self._label(root, "Gemini API Key")
        self.txt_api_key = TextBox()
        self.txt_api_key.Height  = 28
        self.txt_api_key.Padding = Thickness(6)
        self.txt_api_key.Margin  = Thickness(0, 2, 0, 4)
        self.txt_api_key.Text    = load_api_key()
        root.Children.Add(self.txt_api_key)

        lbl_hint = Label()
        lbl_hint.Content    = "Key is saved locally and remembered for next time."
        lbl_hint.Foreground = Brushes.Gray
        lbl_hint.FontSize   = 10
        lbl_hint.Padding    = Thickness(0)
        lbl_hint.Margin     = Thickness(0, 0, 0, 10)
        root.Children.Add(lbl_hint)

        # ── Status ───────────────────────────────────────────────────────────
        self.lbl_status = Label()
        self.lbl_status.Content = ""
        self.lbl_status.Margin  = Thickness(0, 0, 0, 4)
        root.Children.Add(self.lbl_status)

        # ── Render button ────────────────────────────────────────────────────
        self.btn_render = Button()
        self.btn_render.Content    = "Render"
        self.btn_render.Height     = 40
        self.btn_render.FontSize   = 14
        self.btn_render.FontWeight = FontWeights.Bold
        self.btn_render.Click     += self.on_render_clicked
        root.Children.Add(self.btn_render)

        self.Content = root

    # ── Utilities ────────────────────────────────────────────────────────────
    def _label(self, parent, text):
        lbl = Label()
        lbl.Content    = text
        lbl.FontWeight = FontWeights.SemiBold
        lbl.Padding    = Thickness(0)
        parent.Children.Add(lbl)

    def _status(self, msg, color=None):
        self.lbl_status.Content    = msg
        self.lbl_status.Foreground = color or Brushes.SteelBlue

    # ── Event handlers ───────────────────────────────────────────────────────
    def on_view_changed(self, sender, e):
        self.img_preview.Source   = None
        self.exported_image_path  = None
        self._status("")

    def on_export_clicked(self, sender, e):
        idx = self.combo_view.SelectedIndex
        if idx < 0:
            self._status("No view selected.", Brushes.OrangeRed)
            return

        self._status("Exporting view...")
        try:
            path = export_view_to_temp(self.views_3d[idx])
            self.exported_image_path = path

            bmp = BitmapImage()
            bmp.BeginInit()
            bmp.UriSource   = Uri(path)
            bmp.CacheOption = BitmapCacheOption.OnLoad
            bmp.EndInit()
            self.img_preview.Source = bmp

            self._status("View exported. Ready to render.", Brushes.Green)
        except Exception as ex:
            self._status("Export error: " + str(ex), Brushes.Red)

    def on_render_clicked(self, sender, e):
        if not self.exported_image_path:
            self._status("Please export a view first.", Brushes.OrangeRed)
            return

        api_key = self.txt_api_key.Text.strip()
        if not api_key:
            self._status("Please enter a Gemini API key.", Brushes.OrangeRed)
            return

        prompt = self.txt_prompt.Text.strip()
        if not prompt:
            self._status("Please enter a prompt.", Brushes.OrangeRed)
            return

        save_api_key(api_key)

        self.btn_render.IsEnabled = False
        self._status("Sending to Gemini API, please wait...")

        self._render_args = (api_key, prompt, self.exported_image_path)
        t = Thread(ThreadStart(self._render_worker))
        t.IsBackground = True
        t.SetApartmentState(ApartmentState.STA)
        t.Start()

    # ── Background thread ────────────────────────────────────────────────────
    def _render_worker(self):
        api_key, prompt, image_path = self._render_args
        try:
            img_data = call_gemini_api(api_key, prompt, image_path)
            filename = "ai_render_{}.png".format(DateTime.Now.ToString("yyyyMMdd_HHmmss"))
            out_path = Path.Combine(DOWNLOADS_FOLDER, filename)
            File.WriteAllBytes(out_path, img_data)
            self._render_result = ("ok", out_path)
        except Exception as ex:
            self._render_result = ("err", str(ex))
        self.Dispatcher.BeginInvoke(Action(self._render_done))

    def _render_done(self):
        status, data = self._render_result
        if status == "ok":
            self._status("Saved: " + os.path.basename(data) + " in Downloads folder.", Brushes.Green)
            #Process.Start(data)
        else:
            self._status("Error: " + data, Brushes.Red)
        self.btn_render.IsEnabled = True

# ── Entry point ────────────────────────────────────────────────────────────────
views_3d = get_3d_views()
if not views_3d:
    forms.alert("No 3D views found in the project.", "AI Render")
else:
    win = AIRenderWindow(views_3d)
    win.ShowDialog()
