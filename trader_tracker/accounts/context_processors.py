from trading.models import UserProfile


def profile_avatar_url(request):
    avatar_url = None

    if request.user.is_authenticated:
        try:
            profile, _ = UserProfile.objects.get_or_create(user=request.user)
            if profile.avatar:
                avatar_url = profile.avatar.url
        except Exception:
            avatar_url = None

    return {
        'profile_avatar_url': avatar_url,
    }
