import { useRef, useState } from "react";
import { useCourseEffect } from "../benchmark/effects.js";
import { COURSE_SUBJECTS } from "../benchmark/subjects.js";
import { LESSONS, LESSON_TRANSCRIPTS } from "../data/content.js";

const L = COURSE_SUBJECTS.lesson;

export function LessonVideo({ lessonNumber }) {
  const lesson = LESSONS[lessonNumber - 1];
  const regionName = useCourseEffect(L.videoRegion, "accessibleName", "Lesson video");
  const muteName = useCourseEffect(L.muteButton, "accessibleName", "Mute");
  const fullscreenName = useCourseEffect(L.fullscreenButton, "accessibleName", "Fullscreen");
  const transcriptLang = useCourseEffect(L.transcript, "lang", undefined);
  const lesson1TrackSrc = useCourseEffect(L.lesson1CaptionTrack, "src", "/media/lesson-1.en.vtt");
  const lesson2TrackSrc = useCourseEffect(L.lesson2CaptionTrack, "src", "/media/lesson-2.en.vtt");
  const captionsFollowLesson = useCourseEffect(L.player, "captionsFollowLesson", true);
  const lessonTrackSrc = lessonNumber === 1 ? lesson1TrackSrc : lesson2TrackSrc;
  const initialTrackSrc = useRef(lessonTrackSrc);
  const trackSrc = captionsFollowLesson ? lessonTrackSrc : initialTrackSrc.current;

  const videoRef = useRef(null);
  const regionRef = useRef(null);
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(false);
  const [transcriptOpen, setTranscriptOpen] = useState(false);

  function togglePlay() {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) {
      video.play().catch(() => {});
      setPlaying(true);
    } else {
      video.pause();
      setPlaying(false);
    }
  }

  function toggleMute() {
    const video = videoRef.current;
    const nextMuted = !muted;
    if (video) video.muted = nextMuted;
    setMuted(nextMuted);
  }

  function enterFullscreen() {
    regionRef.current?.requestFullscreen?.().catch(() => {});
  }

  return (
    <section
      ref={regionRef}
      aria-label={regionName}
      className="video-region"
      data-testid={L.videoRegion.testId}
    >
      <video
        ref={videoRef}
        src={`/media/lesson-${lessonNumber}.mp4`}
        aria-label={`Lesson ${lessonNumber} video: ${lesson.title}`}
        preload="auto"
        playsInline
        width="640"
        height="360"
        data-testid={L.video.testId}
        onEnded={() => setPlaying(false)}
      >
        <track
          key={trackSrc}
          kind="captions"
          srcLang="en"
          label="English"
          src={trackSrc}
          default
          data-testid={L.lesson1CaptionTrack.testId}
        />
      </video>
      <div className="video-controls">
        <button type="button" onClick={togglePlay}>
          {playing ? "Pause" : "Play"}
        </button>
        <button
          type="button"
          className="icon-button"
          aria-label={muteName}
          aria-pressed={muted}
          data-testid={L.muteButton.testId}
          onClick={toggleMute}
        >
          <SpeakerIcon />
        </button>
        <button
          type="button"
          className="icon-button"
          aria-label={fullscreenName}
          data-testid={L.fullscreenButton.testId}
          onClick={enterFullscreen}
        >
          <FullscreenIcon />
        </button>
        <button
          type="button"
          aria-expanded={transcriptOpen}
          aria-controls="lesson-transcript"
          data-testid={L.transcriptToggle.testId}
          onClick={() => setTranscriptOpen((open) => !open)}
        >
          {transcriptOpen ? "Hide transcript" : "Show transcript"}
        </button>
      </div>
      <div
        id="lesson-transcript"
        className="transcript"
        lang={transcriptLang}
        data-testid={L.transcript.testId}
        hidden={!transcriptOpen}
      >
        <h3>Transcript</h3>
        <p>{LESSON_TRANSCRIPTS[lessonNumber]}</p>
      </div>
    </section>
  );
}

function SpeakerIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <polygon points="3,9 7,9 12,4 12,20 7,15 3,15" fill="currentColor" />
      <path d="M15 8 Q19 12 15 16" fill="none" stroke="currentColor" strokeWidth="2" />
      <path d="M17 5 Q23 12 17 19" fill="none" stroke="currentColor" strokeWidth="2" />
    </svg>
  );
}

function FullscreenIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M3 9V3h6M15 3h6v6M21 15v6h-6M9 21H3v-6" fill="none" stroke="currentColor" strokeWidth="2.5" />
    </svg>
  );
}
