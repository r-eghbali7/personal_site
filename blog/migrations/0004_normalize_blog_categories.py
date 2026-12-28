from django.db import migrations


def normalize(value):
    if not value:
        return ''
    cleaned = str(value).replace('\r', ' ').replace('\n', ' ')
    return ' '.join(cleaned.split())


def clean_categories(apps, schema_editor):
    BlogPost = apps.get_model('blog', 'BlogPost')
    for post in BlogPost.objects.exclude(category='').iterator():
        cleaned = normalize(post.category)
        if cleaned != post.category:
            BlogPost.objects.filter(pk=post.pk).update(category=cleaned)


class Migration(migrations.Migration):
    dependencies = [
        ('blog', '0003_blogcouponclaim_expires_at'),
    ]

    operations = [
        migrations.RunPython(clean_categories, migrations.RunPython.noop),
    ]
