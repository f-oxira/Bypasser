// A single DNS label, never a path or a shell argument.
static bool valid_device(const char *s,size_t n)
{
    if (!n || n>63 || s[0]=='-' || s[n-1]=='-') return false;
    for (size_t i=0;i<n;i++) {
        char c=s[i];
        if (!(c>='0' && c<='9') && !(c>='a' && c<='z') &&
            !(c>='A' && c<='Z') && c!='-') return false;
    }
    return true;
}
