from django import forms

from customers.models import Customer


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Customer
        fields = ("username", "first_name", "last_name", "email")


class DeleteAccountForm(forms.Form):
    """Deleting needs the password again, so an unattended browser is not enough."""
    password = forms.CharField(widget=forms.PasswordInput, strip=False)

    def __init__(self, user: Customer, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self) -> str:
        password = self.cleaned_data["password"]
        if not self.user.check_password(password):
            raise forms.ValidationError("The password is not correct.")
        return password
