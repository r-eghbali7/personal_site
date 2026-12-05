"""Views: courses"""
import json
import mimetypes
import os
import re
from urllib.parse import parse_qs, urlparse
from django.views import View
from django.http import Http404, HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q, Sum
from django.template.loader import render_to_string
from django.urls import reverse
from config.seo import canonical_origin
from .models import Category, Course, Chapter, Lesson, CourseComment, Quiz, FinalProject
from blog.models import BlogPost


def prepare_chapter_media(chapters, user):
    """چیدمان جلسات هر فصل برای پخش.

    وضعیت دسترسی (رایگان / پیش‌نمایش / ثبت‌نام‌شده) فقط یک‌بار برای کل دوره
    محاسبه می‌شود تا از کوئری‌های تکراری (N+1) برای هر جلسه جلوگیری شود.
    """
    chapters = list(chapters)
    if not chapters:
        return chapters
    course = chapters[0].course
    free_or_enrolled = course.is_free or (
        user.is_authenticated and course.is_enrolled(user)
    )
    for chapter in chapters:
        lessons = list(chapter.lessons.all())
        for lesson in lessons:
            lesson.can_play = free_or_enrolled or lesson.is_free_preview
            lesson.player_kind = None
            lesson.player_url = ''
            if not lesson.can_play:
                continue
            if lesson.video_file:
                lesson.player_kind = 'video'
                lesson.player_url = lesson.stream_url
                continue
            if not lesson.video_url:
                continue
            parsed_url = urlparse(lesson.video_url)
            host = parsed_url.hostname or ''
            path_parts = [part for part in parsed_url.path.split('/') if part]
            if host.endswith('youtu.be'):
                video_id = path_parts[0] if path_parts else ''
            elif host.endswith('youtube.com'):
                video_id = parse_qs(parsed_url.query).get('v', [''])[0]
                if not video_id and len(path_parts) > 1 and path_parts[0] in {'embed', 'shorts'}:
                    video_id = path_parts[1]
            else:
                video_id = ''
            if video_id:
                lesson.player_kind = 'embed'
                lesson.player_url = f'https://www.youtube-nocookie.com/embed/{video_id}'
            elif host.endswith('aparat.com'):
                video_hash = path_parts[-1] if path_parts else ''
                if path_parts and path_parts[0] == 'video' and len(path_parts) > 1:
                    video_hash = path_parts[-1]
                if video_hash:
                    lesson.player_kind = 'embed'
                    lesson.player_url = f'https://www.aparat.com/video/video/embed/videohash/{video_hash}/vt/frame'
        chapter.lesson_list = lessons
    return chapters

def is_ajax(request):
    return request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('accept','')

class HomeView(View):
    def get(self, request):
        courses = (
            Course.objects.filter(is_published=True)
            .select_related('category', 'instructor')
            .annotate(
                chapter_count=Count('chapters', distinct=True),
                lesson_count=Count('chapters__lessons', distinct=True),
            )
            .order_by('-created_at')
        )
        course_count = courses.count()
        categories = Category.objects.all()
        latest_posts = (
            BlogPost.objects.filter(is_published=True)
            .select_related('author')
            .order_by('-published_at', '-created_at')[:6]
        )
        latest_podcasts = (
            BlogPost.objects.filter(is_published=True)
            .exclude(podcast_audio_url='')
            .exclude(podcast_audio_url__isnull=True)
            .select_related('author')
            .order_by('-published_at', '-created_at')[:6]
        )
        social_media = [
            {'name': 'تلگرام', 'url': 'https://t.me/hosseintaheri', 'icon': 'send'},
            {'name': 'اینستاگرام', 'url': 'https://instagram.com/hosseintaheri', 'icon': 'camera_alt'},
            {'name': 'یوتیوب', 'url': 'https://youtube.com/@hosseintaheri', 'icon': 'play_circle'},
            {'name': 'گیت‌هاب', 'url': 'https://github.com/hosseintaheri', 'icon': 'code'},
            {'name': 'لینکدین', 'url': 'https://linkedin.com/in/hosseintaheri', 'icon': 'business'},
        ]
        context = {'courses': courses, 'course_count': course_count, 'categories': categories, 'latest_posts': latest_posts, 'latest_podcasts': latest_podcasts, 'social_media': social_media}
        if is_ajax(request):
            return JsonResponse({'courses': [{'id':c.id,'title':c.title,'slug':c.slug,'price':str(c.price)} for c in courses], 'categories':[{'id':c.id,'name':c.name,'slug':c.slug} for c in categories]})
        return render(request, 'home.html', context)

class CourseListView(View):
    def get(self, request):
        qs = Course.objects.filter(is_published=True).select_related('category', 'instructor').annotate(
            chapter_count=Count('chapters', distinct=True),
            student_count=Count(
                'enrollments__user',
                filter=Q(enrollments__is_active=True),
                distinct=True,
            ),
        )
        cat = request.GET.get('category')
        if cat:
            qs = qs.filter(category__slug=cat)
        search_query = request.GET.get('q', '').strip()
        if search_query:
            qs = qs.filter(
                Q(title__icontains=search_query)
                | Q(short_description__icontains=search_query)
                | Q(description__icontains=search_query)
            )
        categories = Category.objects.annotate(
            course_count=Count('courses', filter=Q(courses__is_published=True), distinct=True),
        )
        stats = Course.objects.filter(is_published=True).aggregate(
            published_course_count=Count('id', distinct=True),
            student_count=Count(
                'enrollments__user',
                filter=Q(enrollments__is_active=True),
                distinct=True,
            ),
        )
        context = {
            'courses': qs,
            'categories': categories,
            'selected_category': cat or '',
            'search_query': search_query,
            'result_count': qs.count(),
            **stats,
        }
        if is_ajax(request):
            return JsonResponse({'courses':[{'id':c.id,'title':c.title,'slug':c.slug,'price':str(c.price),'level':c.level} for c in qs]})
        return render(request, 'list_course.html', context)


class QuizListView(View):
    def get(self, request):
        quizzes = Quiz.objects.filter(
            chapter__course__is_published=True,
        ).select_related('chapter__course')
        return render(request, 'quiz_list.html', {'quizzes': quizzes})

class CourseDetailView(View):
    def get(self, request, slug):
        course = get_object_or_404(
            Course.objects.select_related('category', 'instructor'),
            slug=slug,
            is_published=True,
        )
        chapters = prepare_chapter_media(
            course.chapters.prefetch_related('lessons', 'quiz').all(),
            request.user,
        )
        course_comments = list(
            course.comments.filter(is_approved=True).select_related('user')
        )
        from django.utils.html import strip_tags
        plain = ' '.join(strip_tags(course.description or '').split())
        meta_description = (course.short_description or plain)[:160]
        has_video = (
            (Q(video_file__isnull=False) & ~Q(video_file=''))
            | Q(video_url__gt='')
        )
        lesson_stats = Lesson.objects.filter(
            chapter__course=course,
        ).aggregate(
            total_video_duration=Sum(
                'duration_seconds',
                filter=has_video,
                default=0,
            ),
            total_videos=Count('pk', filter=has_video),
            total_lessons=Count('pk'),
        )
        total_video_duration = lesson_stats['total_video_duration']

        # دوره‌های پیشنهادی: ابتدا هم‌دسته‌ها و در صورت کمبود، سایر دوره‌های منتشرشده سایت.
        related_courses = list(
            Course.objects.filter(is_published=True, category=course.category)
            .exclude(pk=course.pk)
            .select_related('category')[:3]
        ) if course.category else []
        if len(related_courses) < 3:
            needed = 3 - len(related_courses)
            related_courses += list(
                Course.objects.filter(is_published=True)
                .exclude(pk=course.pk)
                .exclude(pk__in=[c.pk for c in related_courses])
                .select_related('category')[:needed]
            )

        # مقالات مرتبط: مقالات هم‌موضوع دوره و در صورت کمبود، جدیدترین مقالات سایت.
        article_qs = BlogPost.objects.filter(is_published=True)
        related_articles = []
        if course.category:
            related_articles = list(
                article_qs.filter(
                    Q(category__icontains=course.category.name)
                    | Q(tags__icontains=course.category.name)
                )[:3]
            )
        if len(related_articles) < 3:
            related_articles += list(
                article_qs.exclude(pk__in=[p.pk for p in related_articles])
                [:3 - len(related_articles)]
            )

        context = {
            'course': course,
            'meta_description': meta_description,
            'seo_image': f'{canonical_origin(request)}{course.thumbnail.url}' if course.thumbnail else '',
            'pages': {
                'title': course.title,
                'description': meta_description,
                'canonical': f'{canonical_origin(request)}{request.path}',
            },
            'chapters': chapters,
            'enrolled': course.is_enrolled(request.user),
            'final_project': FinalProject.objects.filter(course=course).first(),
            'course_comments': course_comments,
            'course_comment_count': len(course_comments),
            'faqs': course.faqs.filter(is_published=True),
            'related_courses': related_courses,
            'related_articles': related_articles,
            'total_video_duration_hours': total_video_duration // 3600,
            'total_video_duration_minutes': (total_video_duration % 3600) // 60,
            'total_video_count': lesson_stats['total_videos'],
            'total_lessons': lesson_stats['total_lessons'],
            'enterprise_project_count': course.enterprise_project_count,
        }
        if is_ajax(request):
            return JsonResponse({'course':{'id':course.id,'title':course.title,'slug':course.slug,'price':str(course.price)},'chapters':[{'id':ch.id,'title':ch.title} for ch in chapters]})
        return render(request, 'detail_course.html', context)


class CourseCommentCreateView(View):
    """ثبت دیدگاه دوره؛ برای درخواست‌های AJAX پاسخ JSON برمی‌گرداند."""

    MAX_LENGTH = 2000

    def _redirect_url(self, course):
        return f"{reverse('courses:detail', kwargs={'slug': course.slug})}#reviews"

    def _error(self, request, course, message, is_ajax):
        if is_ajax:
            return JsonResponse({'error': message}, status=400)
        messages.error(request, message)
        return redirect(self._redirect_url(course))

    def post(self, request, slug):
        course = get_object_or_404(Course, slug=slug, is_published=True)
        is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

        if not request.user.is_authenticated:
            if is_ajax:
                return JsonResponse({'error': 'login required'}, status=401)
            return redirect(f"{reverse('accounts:login')}?next={request.path}")

        body = (request.POST.get('body') or '').strip()
        if len(body) < 2:
            return self._error(request, course, 'متن دیدگاه خیلی کوتاه است.', is_ajax)
        if len(body) > self.MAX_LENGTH:
            return self._error(
                request,
                course,
                f'متن دیدگاه حداکثر {self.MAX_LENGTH} نویسه است.',
                is_ajax,
            )

        comment = CourseComment.objects.create(
            course=course,
            user=request.user,
            body=body,
        )

        if is_ajax:
            return JsonResponse({
                'message': 'دیدگاه شما ثبت شد.',
                'level': 'success',
                'html': render_to_string(
                    'includes/comment_item.html',
                    {'comment': comment},
                    request=request,
                ),
                'comment_count': course.comments.filter(is_approved=True).count(),
            })

        messages.success(request, 'دیدگاه شما ثبت شد.')
        return redirect(self._redirect_url(course))


class ChapterDetailView(View):
    def get(self, request, course_slug, chapter_id):
        course = get_object_or_404(
            Course.objects.select_related('instructor'),
            slug=course_slug,
            is_published=True,
        )
        chapter = get_object_or_404(
            Chapter.objects.prefetch_related('lessons', 'quiz'),
            pk=chapter_id,
            course=course,
        )
        prepare_chapter_media([chapter], request.user)
        context = {
            'course': course,
            'chapter': chapter,
            'chapters': course.chapters.all(),
            'enrolled': course.is_enrolled(request.user),
        }
        return render(request, 'chapter_detail.html', context)

class LessonView(View):
    def dispatch(self, request, *args, **kwargs):
        self.course = get_object_or_404(Course, slug=kwargs['course_slug'], is_published=True)
        self.lesson = get_object_or_404(
            Lesson,
            pk=kwargs['lesson_id'],
            chapter__course=self.course,
        )
        if not self.lesson.can_access(request.user):
            if not request.user.is_authenticated:
                return redirect(f"{reverse('accounts:login')}?next={request.path}")
            raise Http404
        return super().dispatch(request, *args, **kwargs)

    def get(self, request, course_slug, lesson_id):
        course = self.course
        lesson = self.lesson
        context = {'course': course, 'lesson': lesson}
        if is_ajax(request):
            return JsonResponse({'lesson':{'id':lesson.id,'title':lesson.title,'video_url':lesson.video_url}})
        return render(request, 'lesson_detail.html', context)

VIDEO_RANGE_RE = re.compile(r'^bytes=(\d*)-(\d*)$')
VIDEO_CHUNK_SIZE = 64 * 1024


def _iter_file(handle, length):
    """خواندن تکه‌تکه فایل برای استریم ویدیو و بستن آن در پایان."""
    try:
        remaining = length
        while remaining > 0:
            chunk = handle.read(min(VIDEO_CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk
    finally:
        handle.close()


class LessonVideoView(View):
    """پخش امن فایل ویدیوی جلسه با بررسی دسترسی و پشتیبانی از Range.

    مسیر واقعی فایل در MEDIA داخل صفحه چاپ نمی‌شود و برای هر درخواست دسترسی
    کاربر بررسی می‌شود؛ فایل هم با Content-Disposition: inline سرو می‌شود.
    """

    def get(self, request, course_slug, lesson_id):
        course = get_object_or_404(Course, slug=course_slug, is_published=True)
        lesson = get_object_or_404(
            Lesson.objects.select_related('chapter__course'),
            pk=lesson_id,
            chapter__course=course,
        )
        if not lesson.can_access(request.user):
            if not request.user.is_authenticated:
                return redirect(f"{reverse('accounts:login')}?next={request.path}")
            raise Http404
        if not lesson.video_file:
            raise Http404
        try:
            path = lesson.video_file.path
        except (AttributeError, NotImplementedError, ValueError):
            raise Http404
        if not os.path.isfile(path):
            raise Http404

        size = os.path.getsize(path)
        content_type = mimetypes.guess_type(path)[0] or 'video/mp4'
        start, end, status = 0, size - 1, 200

        range_header = request.headers.get('Range', '').strip()
        if range_header:
            match = VIDEO_RANGE_RE.match(range_header)
            if match:
                raw_start, raw_end = match.groups()
                if raw_start:
                    start = int(raw_start)
                    end = int(raw_end) if raw_end else size - 1
                elif raw_end:
                    start = max(size - int(raw_end), 0)
                if start >= size or start > end:
                    response = HttpResponse(status=416)
                    response['Content-Range'] = f'bytes */{size}'
                    return response
                end = min(end, size - 1)
                status = 206

        length = end - start + 1 if size else 0
        handle = open(path, 'rb')
        handle.seek(start)
        response = StreamingHttpResponse(
            _iter_file(handle, length),
            status=status,
            content_type=content_type,
        )
        response['Content-Length'] = str(length)
        response['Accept-Ranges'] = 'bytes'
        if status == 206:
            response['Content-Range'] = f'bytes {start}-{end}/{size}'
        response['Content-Disposition'] = 'inline'
        # کش مرورگر: کاربر مجاز یک بار ویدیو را می‌گیرد و در بازدید دوباره
        # یا جابه‌جایی در تایم‌لاین، فایل از کش محلی خوانده می‌شود. private است
        # تا کش‌های مشترک نسخه‌ی محافظت‌شده را ذخیره نکنند.
        response['Cache-Control'] = 'private, max-age=86400'
        response['X-Content-Type-Options'] = 'nosniff'
        return response


class QuizView(LoginRequiredMixin, View):
    def get(self, request, quiz_id):
        quiz = get_object_or_404(Quiz, pk=quiz_id)
        if not quiz.chapter.course.is_free and not quiz.chapter.course.is_enrolled(request.user):
            raise Http404
        questions = quiz.questions.prefetch_related('choices')
        context = {'quiz': quiz, 'questions': questions}
        if is_ajax(request):
            return JsonResponse({'quiz':{'id':quiz.id,'title':quiz.title,'pass_score':quiz.pass_score},'questions':[{'id':q.id,'body':q.body,'choices':[{'id':c.id,'text':c.text} for c in q.choices.all()]} for q in questions]})
        return render(request, 'quiz.html', context)

class QuizSubmitView(LoginRequiredMixin, View):
    def post(self, request, quiz_id):
        quiz = get_object_or_404(Quiz, pk=quiz_id)
        if not quiz.chapter.course.is_free and not quiz.chapter.course.is_enrolled(request.user):
            raise Http404
        # فقط برای درخواست‌های JSON بدنه را مستقیم می‌خوانیم تا با CSRF تداخل نکند.
        if request.content_type == 'application/json':
            try:
                data = json.loads(request.body or '{}')
            except (json.JSONDecodeError, UnicodeDecodeError):
                data = request.POST
        else:
            data = request.POST
        answers = data.get('answers', {})
        if not isinstance(answers, dict):
            return JsonResponse({'error': 'answers must be an object'}, status=400)
        total = quiz.questions.count()
        questions = quiz.questions.prefetch_related('choices')
        correct = 0
        for q in questions:
            choice_id = answers.get(str(q.id))
            if not choice_id:
                continue
            try:
                choice_id = int(choice_id)
            except (TypeError, ValueError):
                continue
            correct += bool(
                any(c.id == choice_id and c.is_correct for c in q.choices.all())
            )
        score = int((correct/total)*100) if total else 0
        from courses.models import QuizAttempt
        QuizAttempt.objects.create(user=request.user, quiz=quiz, score=score)
        return JsonResponse({'score': score, 'passed': score >= quiz.pass_score})

class FinalProjectView(LoginRequiredMixin, View):
    def get(self, request, course_slug):
        course = get_object_or_404(Course, slug=course_slug)
        if not course.is_free and not course.is_enrolled(request.user):
            raise Http404
        project = get_object_or_404(FinalProject, course=course)
        context = {'course': course, 'project': project}
        if is_ajax(request):
            return JsonResponse({'project':{'id':project.id,'title':project.title,'description':project.description}})
        return render(request, 'project.html', context)
    def post(self, request, course_slug):
        course = get_object_or_404(Course, slug=course_slug)
        if not course.is_free and not course.is_enrolled(request.user):
            raise Http404
        project = get_object_or_404(FinalProject, course=course)
        from courses.models import ProjectSubmission
        submitted_file = request.FILES.get('file')
        if not submitted_file:
            return JsonResponse({'error': 'a submission file is required'}, status=400)
        ProjectSubmission.objects.create(
            user=request.user,
            project=project,
            submitted_file=submitted_file,
            description=request.POST.get('description', ''),
        )
        return JsonResponse({'success': True})
