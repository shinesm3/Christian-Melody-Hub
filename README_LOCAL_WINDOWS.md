# Local Windows Bible Quiz Shorts

This local setup generates review videos without contacting YouTube. It keeps the existing IndicF5 model revision, reference recording, and transcript, with narration at 0.82x. Local audio, configuration, generated files, and credentials are ignored by Git.

## 1. Install dependencies

Open PowerShell in this repository folder and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
& .\setup_windows.ps1
```

The project workflow uses Python 3.10. The setup prefers Python 3.10 and accepts Python 3.11 when that is the installed version. It creates the virtual environment at `%USERPROFILE%\Documents\Codex\.venvs\cmh-quiz` to keep installed package paths short, installs CPU PyTorch and the same IndicF5/Transformers versions used by the quiz workflow, and installs FFmpeg if it is missing. CPU generation can take a while. Cards are rendered with Windows' text layout and the Nirmala UI Malayalam font, which shapes Malayalam correctly without Pillow's optional RAQM support.

## 2. Sign in to Hugging Face

Accept the model conditions on the [IndicF5 page](https://huggingface.co/ai4bharat/IndicF5), then from the repository folder run:

```powershell
& "$env:USERPROFILE\Documents\Codex\.venvs\cmh-quiz\Scripts\python.exe" -c "from huggingface_hub.cli.hf import main; main()" auth login
```

Paste a Hugging Face read token when prompted. The token is saved in the Hugging Face user cache, not this repository.

## 3. Configure the existing cloned voice

Create a local voice folder and copy the **same original recording** used for the existing voice into it. The repository's GitHub secret is write-only, so this setup cannot retrieve the audio from GitHub. Use the source OGG/WAV file you originally encoded for the secret.

```powershell
New-Item -ItemType Directory -Force .\cmh\local | Out-Null
Copy-Item 'C:\path\to\your\existing-voice-reference.ogg' .\cmh\local\voice_reference.ogg
Copy-Item .env.local.example .env.local
notepad .env.local
```

In `.env.local`, set `VOICE_REFERENCE_TEXT` to the exact Malayalam words spoken in that recording. Preserve the current voice by using the same audio and transcript already configured for the workflow. Do not commit or share these private files.

## 4. Render a local-only preview

Generate a particular quiz (for example, question `001`):

```powershell
.\run_local_quiz.ps1 -QuestionId 001
```

IndicF5 can take several minutes per voice line on CPU. If a render stops after creating some voice clips, resume with:

```powershell
.\run_local_quiz.ps1 -QuestionId 001 -ReuseAudio
```

This reuses existing local voice clips and generates any missing ones. `VOICE_SPEED` defaults to `0.82`, `NFE_STEPS` to `32`, and `MUSIC_LEVEL` to `0.07`.

The PowerShell helper defaults to question `001`; pass `-QuestionId 002` to choose another. Local mode does not use YouTube credentials, does not update `quiz_state.json`, and does not upload anything. The rendered file is `work_quiz_short\quiz_short.mp4`.

Inspect the video and report any narration or visual changes. Local rendering requires explicit `--local`; the existing workflow explicitly uses `--upload`.

