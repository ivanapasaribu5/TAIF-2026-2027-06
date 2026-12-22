<nav class="navbar navbar-light bg-light">
    <div class="d-flex flex-row align-items-center">
        <a class="navbar-brand" href="https://ditenun.com" style="color: #002ba3; font-weight:600">
            <img src="img/misc/ditenun-logo.png" height="60" class="d-inline-block align-middle" alt="" 
            style="vertical-align: text-top; margin-right: 20px;">
            DiTenun
        </a>
        <ul class="nav custom-menu" style="margin-left: 50px">
            <li class="nav-item"><a style="color: #1b2842" href="https://ditenun.com/about/">Tentang</a></li>
            <li class="nav-item"><a style="color: #1b2842" href="https://ditenun.com/our-product/">Produk</a></li>
            <li class="nav-item"><a style="color: #1b2842" href="http://ulospedia.ditenun.com/">Ulospedia</a></li>
        </ul>
    </div>
    <div class="d-flex flex-row align-items-center">
        <ul class="nav auth-btn">
            <li><a class="btn regis-btn" href="{{ route('register') }}">Daftar</a></a></li>
            <li><a href="{{ route('login') }}" class="btn btn-primary login-btn" style="color: white">Masuk</a></li>
        </ul>
    </div>
    <!-- <div class="ml-3">
        button login as admin ulospedia
        <a href="http://ulospedia.ditenun.com/admin/login" class="btn btn-primary login-btn" style="color: white">Masuk sebagai Admin</a>
    </div> -->
</nav>