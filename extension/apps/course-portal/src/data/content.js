export const SITE_NAME = "Halden Academy";

export const COURSES = Object.freeze([
  Object.freeze({
    id: "data-analysis",
    category: "data",
    title: "Data Analysis Basics",
    path: "/course/data-analysis",
    thumbnail: "/images/thumb-data-analysis.svg",
    description: "Read charts, summarise data and build your first analysis in four short lessons.",
    instructor: "Maya Ortiz",
    startDate: "2026-09-07",
    startLabel: "7 September 2026",
    rating: 4.6,
  }),
  Object.freeze({
    id: "visual-design",
    category: "design",
    title: "Visual Design Foundations",
    path: "/course/visual-design",
    thumbnail: "/images/thumb-visual-design.svg",
    description: "Learn layout, colour and typography basics for clear visual communication.",
    instructor: "Lena Fischer",
    startDate: "2026-10-05",
    startLabel: "5 October 2026",
    rating: 4.2,
  }),
  Object.freeze({
    id: "statistics",
    category: "data",
    title: "Statistics for Research",
    path: "/course/statistics",
    thumbnail: "/images/thumb-statistics.svg",
    description: "Design studies, test hypotheses and report statistical results with confidence.",
    instructor: "Daniel Weber",
    startDate: "2026-08-17",
    startLabel: "17 August 2026",
    rating: 4.8,
  }),
  Object.freeze({
    id: "spanish",
    category: "languages",
    title: "Español conversacional A1",
    titleLang: "es",
    path: "/course/spanish",
    thumbnail: "/images/thumb-spanish.svg",
    description: "Practise everyday Spanish conversations for complete beginners.",
    instructor: "Carmen Ruiz",
    startDate: "2026-11-02",
    startLabel: "2 November 2026",
    rating: 4.4,
  }),
]);

export const COURSE_CATEGORIES = Object.freeze([
  Object.freeze({ key: "data", label: "Data courses" }),
  Object.freeze({ key: "design", label: "Design courses" }),
  Object.freeze({ key: "languages", label: "Language courses" }),
]);

export const SORT_OPTIONS = Object.freeze([
  Object.freeze({ key: "newest", label: "Newest first" }),
  Object.freeze({ key: "rating", label: "Highest rated" }),
  Object.freeze({ key: "title", label: "A–Z" }),
]);

export function sortCourses(courses, sortKey) {
  const list = [...courses];
  if (sortKey === "newest") {
    return list.sort((a, b) => b.startDate.localeCompare(a.startDate));
  }
  if (sortKey === "rating") {
    return list.sort((a, b) => b.rating - a.rating);
  }
  return list.sort((a, b) => a.title.localeCompare(b.title, "en"));
}

export const FEATURED_SLIDES = Object.freeze([
  Object.freeze({ courseId: "data-analysis", title: "Data Analysis Basics", blurb: "Start reading charts with confidence. Starts 7 September 2026." }),
  Object.freeze({ courseId: "visual-design", title: "Visual Design Foundations", blurb: "Layout, colour and type for clear communication. Starts 5 October 2026." }),
  Object.freeze({ courseId: "statistics", title: "Statistics for Research", blurb: "From study design to reporting results. Starts 17 August 2026." }),
]);

export const LESSONS = Object.freeze([
  Object.freeze({ number: 1, title: "Reading bar charts", path: "/course/data-analysis/lesson-1", video: true, required: true }),
  Object.freeze({ number: 2, title: "Mean and median", path: "/course/data-analysis/lesson-2", video: true, required: true }),
  Object.freeze({ number: 3, title: "Building charts", path: "/course/data-analysis/lesson-3", video: false, required: true }),
  Object.freeze({ number: 4, title: "Correlation", path: "/course/data-analysis/lesson-4", video: false, required: false }),
]);

export function lessonLabel(lesson) {
  return `Lesson ${lesson.number}: ${lesson.title}`;
}

export const LESSON_TRANSCRIPTS = Object.freeze({
  1: "Welcome to lesson one, reading bar charts. This chart compares sales across four regions. The tallest bar shows the North region. Do not start the vertical axis above zero. Starting above zero exaggerates the differences between bars. Submit the chart exercise by Friday.",
  2: "In this lesson, we compare the mean and the median. The median is the middle value when the data are sorted. Use the median when the data contain extreme outliers. Each quiz in this module takes about ten minutes.",
});

export const SYLLABUS_MODULES = Object.freeze([
  Object.freeze({ number: 1, title: "Module 1: Reading charts", body: "Bar charts, axes, scales and labels. Includes Lesson 1." }),
  Object.freeze({ number: 2, title: "Module 2: Mean and median", body: "Measures of central tendency: how to calculate the mean and the median and when to use each. Includes Lesson 2." }),
  Object.freeze({ number: 3, title: "Module 3: Building charts", body: "Choosing a chart type and building bar and line charts from a table. Includes Lessons 3 and 4." }),
]);

export const OFFLINE_LESSONS_INITIAL = Object.freeze({ 1: true, 2: true, 3: false, 4: false });

export const ASSESSMENT_CRITERIA = Object.freeze([
  "Quiz 1: 10% of the course grade",
  "Project: 30% of the course grade",
  "Midterm: 20% of the course grade",
  "Final exam: 40% of the course grade",
]);

export const COURSE_SCHEDULE = Object.freeze([
  "Week 1 (from 7 September): Lesson 1, Reading bar charts",
  "Week 2 (from 14 September): Lesson 2, Mean and median; Quiz 1 on Friday",
  "Week 3 (from 21 September): chart exercise due Friday, 25 September",
  "Week 4 (from 28 September): Lessons 3 and 4",
]);

export const GRADEBOOK = Object.freeze({
  autumn: Object.freeze({
    label: "Autumn term",
    caption: "Data Analysis Basics, Autumn term 2026",
    rows: Object.freeze([
      Object.freeze({ key: "quiz1", label: "Quiz 1", score: "18/20", weight: "10%", due: "18 September 2026", status: "Graded" }),
      Object.freeze({ key: "project", label: "Project", score: "42/50", weight: "30%", due: "23 October 2026", status: "Graded" }),
      Object.freeze({ key: "midterm", label: "Midterm", score: "35/40", weight: "20%", due: "6 November 2026", status: "Graded" }),
      Object.freeze({ key: "final", label: "Final exam", score: "Not graded", weight: "40%", due: "18 December 2026", status: "Not yet taken" }),
    ]),
    total: Object.freeze({ score: "95/110", weight: "100%", due: "18 December 2026", status: "In progress" }),
  }),
  spring: Object.freeze({
    label: "Spring term",
    caption: "Statistics for Research, Spring term 2027",
    rows: Object.freeze([
      Object.freeze({ key: "quiz1", label: "Quiz 1", score: "Not graded", weight: "10%", due: "19 February 2027", status: "Not started" }),
      Object.freeze({ key: "project", label: "Project", score: "Not graded", weight: "30%", due: "26 March 2027", status: "Not started" }),
      Object.freeze({ key: "midterm", label: "Midterm", score: "Not graded", weight: "20%", due: "9 April 2027", status: "Not started" }),
      Object.freeze({ key: "final", label: "Final exam", score: "Not graded", weight: "40%", due: "11 June 2027", status: "Not started" }),
    ]),
    total: Object.freeze({ score: "0/0", weight: "100%", due: "11 June 2027", status: "Not started" }),
  }),
});

export const LIVE_SESSIONS = Object.freeze([
  Object.freeze({ key: "monday", day: "Monday", morning: "Lecture, 09:00–10:30", afternoon: "Lab, 14:00–16:00" }),
  Object.freeze({ key: "wednesday", day: "Wednesday", morning: "Lecture, 09:00–10:30", afternoon: "Office hours, 14:00–15:00" }),
  Object.freeze({ key: "friday", day: "Friday", morning: "Q&A, 09:00–10:00", afternoon: "No session" }),
]);

export const ENROLLED_EMAIL = "maya@halden.example";

export const COURSE_LANGUAGES = Object.freeze([
  Object.freeze({ code: "en", label: "English" }),
  Object.freeze({ code: "es", label: "Spanish" }),
  Object.freeze({ code: "de", label: "German" }),
]);

export const MONTHS = Object.freeze([
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
]);
