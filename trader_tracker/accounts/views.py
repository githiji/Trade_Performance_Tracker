from django.shortcuts import render, redirect
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import logout

from trading.models import UserProfile

from .forms import RegisterForm, UserAccountForm, UserProfileForm

# Create your views here.
def register(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)  # also fixed missing POST data
        if form.is_valid():
            form.save()
            return redirect('login')  # Optional: redirect to login after register
        return render(request, 'accounts/register.html', {"form": form})
    else:
        form = RegisterForm()
        return render(request, 'accounts/register.html', {"form": form})


@login_required(login_url='/login')
def profile(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    if request.method == 'POST':
        account_form = UserAccountForm(request.POST, instance=request.user)
        profile_form = UserProfileForm(request.POST, request.FILES, instance=profile)
        if account_form.is_valid() and profile_form.is_valid():
            account_form.save()
            profile_form.save()
            messages.success(request, "Your profile was updated.")
            return redirect('profile')

        messages.error(request, "Please fix the errors below.")
    else:
        account_form = UserAccountForm(instance=request.user)
        profile_form = UserProfileForm(instance=profile)

    return render(request, 'accounts/profile.html', {
        'account_form': account_form,
        'profile_form': profile_form,
        'profile': profile,
    })


def logout_view(request):
    logout(request)
    return render(request, 'accounts/logout.html')
