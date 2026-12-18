from django import forms


class PilotEnquiryForm(forms.Form):
    name = forms.CharField(max_length=120, widget=forms.TextInput(attrs={"autocomplete": "name"}))
    email = forms.EmailField(max_length=254, widget=forms.EmailInput(attrs={"autocomplete": "email", "dir": "ltr"}))
    organisation = forms.CharField(max_length=160, required=False, widget=forms.TextInput(attrs={"autocomplete": "organization"}))
    message = forms.CharField(max_length=3000, widget=forms.Textarea(attrs={"rows": 5}))
