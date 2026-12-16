// SPDX-License-Identifier: AGPL-3.0-only
// Adapter for the upstream macOS whisper.xcframework distribution.
// Accepts only the PCM16 WAV layout produced by media::wav in the Rust host.
// This is not a general media file reader.
#include <whisper.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int load_audio(const char *file, float **samples) {
    FILE *f = fopen(file, "rb");
    uint8_t h[44];
    if (!f) return -1;
    if (fread(h, 1, sizeof(h), f) != sizeof(h) || memcmp(h, "RIFF", 4)
        || memcmp(h+8, "WAVEfmt ", 8) || memcmp(h+20,"\1\0\1\0\200\76\0\0",8)
        || memcmp(h+32,"\2\0\20\0data",8)) {
        fclose(f);
        return -1;
    }
    uint32_t bytes;
    memcpy(&bytes,h+40,4);
    if (!bytes || bytes % 2 || bytes > 4000000) { fclose(f); return -1; }
    int count = (int) (bytes/2);
    int16_t *src = malloc(bytes);
    int ok = src && fread(src,2,count,f) == (size_t)count && fgetc(f) == EOF;
    fclose(f);
    if (!ok) { free(src); return -1; }
    *samples = malloc(sizeof(float)*count);
    if (!*samples) { free(src); return -1; }
    for (int i=0;i<count;i++) (*samples)[i] = src[i]/32768.0f;
    free(src);
    return count;
}

int main(int argc, char **argv) {
    const char *path = NULL, *model = NULL, *prefix = NULL, *language = "auto";
    bool gpu = true, translate = false;
    for (int i=1;i<argc;i++) {
        const char *a = argv[i];
        if (!strcmp(a,"-ng")) gpu=false;
        else if (!strcmp(a,"--translate")) translate=true;
        else if (!strcmp(a,"-nt") || !strcmp(a,"-otxt")) continue;
        else if (i+1>=argc) return 2;
        else if (!strcmp(a,"-m")) model=argv[++i];
        else if (!strcmp(a,"-f")) path=argv[++i];
        else if (!strcmp(a,"-l")) language=argv[++i];
        else if (!strcmp(a,"-of")) prefix=argv[++i];
        else return 2;
    }
    if (!path || !prefix || !model) return 2;
    char output[4096];
    int n = snprintf(output,sizeof(output),"%s.txt",prefix);
    if (n<0 || (size_t)n>=sizeof(output)) return 2;
    float *pcm=NULL;
    int count=load_audio(path,&pcm);
    if (count<=0) return 3;
    struct whisper_context_params ctx=whisper_context_default_params();
    ctx.use_gpu=gpu;
    struct whisper_context *w=whisper_init_from_file_with_params(model,ctx);
    if (!w) { free(pcm); return 4; }
    struct whisper_full_params p=whisper_full_default_params(WHISPER_SAMPLING_BEAM_SEARCH);
    p.language=language;
    p.translate=translate;
    p.no_timestamps=true;
    p.print_progress=false;
    p.print_realtime=false;
    p.print_timestamps=false;
    int rc=whisper_full(w,p,pcm,count);
    free(pcm);
    if (!rc) {
        if (!strcmp(language,"auto")) {
            int id=whisper_full_lang_id(w);
            if (id>=0) fprintf(stderr,"auto-detected language: %s\n",whisper_lang_str(id));
        }
        FILE *out=fopen(output,"wx");
        if (out) {
            for (int i=0;i<whisper_full_n_segments(w);i++)
                if (fputs(whisper_full_get_segment_text(w,i),out)<0) rc=5;
            if (fclose(out)) rc=5;
        } else rc=5;
    }
    whisper_free(w);
    return rc ? 5 : 0;
}
